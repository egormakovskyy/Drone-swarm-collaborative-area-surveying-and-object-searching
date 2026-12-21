"""@file
@brief Интерфейс настройки и запуска экспериментов и автотестов.
"""

# experiments/window.py
import os
import random
import threading
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText

from src.config import EXPERIMENT_PARAMS, LIMITS, DEFAULTS, STRATEGY_ORDER
from experiments.runner import build_matrix, run_batch, make_summary
from experiments.make_plots import plot_metrics, plot_lag, plot_resilience

RESULTS_DIR = "results"
TESTS_DIR = Path(__file__).resolve().parents[1] / "tests"
SPEC_STEPS = {
    "speed": 1.0,
    "sensor": 1.0,
    "comm_radius": 5.0,
    "comm_interval": 0.2,
    "p_fail": 0.005,
    "mountain_pct": 5.0,
}
SPEC_LABELS = {
    "speed": "Скорость",
    "sensor": "Радиус сенсора",
    "comm_radius": "Радиус связи",
    "comm_interval": "Интервал обмена",
    "p_fail": "Шанс отказа",
    "mountain_pct": "% гор",
}


def _values_from_range(lo, hi, step):
    """@brief Формирует последовательность значений параметра с заданным шагом.

    @param lo Нижняя граница.
    @param hi Верхняя граница.
    @param step Шаг изменения.
    @return Список значений диапазона.
    """
    if step <= 0: return [lo]
    if hi < lo: lo, hi = hi, lo
    vals = []
    v = lo
    for _ in range(10000):
        if v > hi + 1e-9: break
        vals.append(round(v, 6))
        v += step
    return vals or [lo]


class LogicTestResult(unittest.TestResult):
    """@brief Результаты unittest со списком успешно выполненных проверок."""

    def __init__(self):
        """@brief Создаёт хранилище успешных проверок."""
        super().__init__()
        self.passed = []

    def addSuccess(self, test):
        """@brief Регистрирует успешную проверку для вывода в отчёте.

        @param test Экземпляр теста.
        """
        super().addSuccess(test)
        self.passed.append(test)


class ExperimentApp:
    """@brief Окно Tkinter для настройки серий и просмотра результатов проверок."""
    def __init__(self, root):
        """@brief Задаёт начальные значения полей и открывает меню.

        @param root Главное окно Tkinter.
        """
        self.root = root
        self.current_out_dir = RESULTS_DIR
        self.root.title("Drone Swarm — эксперименты")
        self.state = "menu"
        self.worker = None
        self.stop_flag = threading.Event()
        self.progress_done = 0
        self.progress_total = 0
        self.progress_current = ""
        self.progress_error = None
        self.progress_finished = False
        self.current_raw_path = ""

        self.strat_sel = {s: tk.BooleanVar(value=True) for s in STRATEGY_ORDER}
        self.boids_mode = tk.StringVar(value="перебор")

        self.nd_lo = tk.IntVar(value=3)
        self.nd_hi = tk.IntVar(value=5)
        self.nt_lo = tk.IntVar(value=2)
        self.nt_hi = tk.IntVar(value=2)

        # Новые сиды
        self.seeds_t = tk.IntVar(value=10)
        self.seed_mode_t = tk.StringVar(value="от 0")
        self.seeds_m = tk.IntVar(value=1)
        self.seed_mode_m = tk.StringVar(value="от 0")

        # Спецпараметры (по умолчанию 0-0% гор)
        self.spec_lo = {}
        self.spec_hi = {}
        for k in EXPERIMENT_PARAMS:
            default_val = DEFAULTS[k]
            if k == "mountain_pct":
                default_val = 0  # В экспериментах по умолчанию равнина
            self.spec_lo[k] = tk.DoubleVar(value=default_val)
            self.spec_hi[k] = tk.DoubleVar(value=default_val)

        os.makedirs(RESULTS_DIR, exist_ok=True)
        self.lag_out_path = tk.StringVar(value=os.path.abspath(os.path.join(RESULTS_DIR, "fig_lag.png")))
        self._show_menu()

    def _clear(self):
        """@brief Удаляет элементы текущего экрана."""
        for w in self.root.winfo_children():
            w.destroy()

    def _show_menu(self):
        """@brief Показывает выбор экспериментов и автотестов."""
        self.state = "menu"
        self._clear()
        self.root.geometry("")

        tk.Label(self.root, text="Эксперименты", font=("Consolas", 16, "bold")).pack(pady=15)
        for title, command in (
            ("Тест метрик", self._show_metrics),
            ("Тест масштабируемости", self._show_scale),
            ("Автотесты логики", self._run_logic_tests),
            ("Выход", self.root.destroy),
        ):
            tk.Button(self.root, text=title, width=28, height=2, command=command).pack(padx=40, pady=5)

    def _run_logic_tests(self):
        """@brief Запускает проверки логики и выводит результаты в окне."""
        self.state = "logic"
        self._clear()
        self.root.geometry("760x510")
        tk.Label(self.root, text="Автотесты логики", font=("Consolas", 16, "bold")).pack(pady=10)
        summary = tk.Label(self.root, text="Выполняются проверки…", font=("Consolas", 12, "bold"))
        summary.pack()
        footer = tk.Frame(self.root)
        footer.pack(side="bottom", fill="x", padx=10, pady=10)
        tk.Button(footer, text="Назад", width=14, command=self._show_menu).pack(side="right", padx=4)
        tk.Button(footer, text="Запустить снова", width=18, command=self._run_logic_tests).pack(side="right", padx=4)
        report = ScrolledText(self.root, wrap="word", font="TkDefaultFont", padx=10, pady=8, spacing3=7)
        report.pack(fill="both", expand=True, padx=14, pady=(10, 0))
        report.tag_configure("ok", foreground="#16733a")
        report.tag_configure("error", foreground="#b22222")
        report.tag_configure("skip", foreground="#885500")
        self.root.update_idletasks()

        def row(test, status, tag, details=""):
            """@brief Добавляет в отчёт название теста, статус и подробности.

            @param test Экземпляр теста.
            @param status Текст результата.
            @param tag Стиль строки отчёта.
            @param details Подробности ошибки.
            """
            report.insert("end", status + "   ", tag)
            report.insert("end", (test.shortDescription() or str(test)) + "\n")
            if details:
                report.insert("end", details.rstrip() + "\n\n")

        try:
            suite = unittest.TestLoader().discover(str(TESTS_DIR), top_level_dir=str(TESTS_DIR.parent))
            result = LogicTestResult()
            suite.run(result)
            if not result.testsRun and not result.errors:
                summary.config(text="В папке tests нет автотестов.")
                return
            summary.config(text=f"Пройдено {len(result.passed)} из {result.testsRun}")
            for test, details in result.failures + result.errors:
                row(test, "Ошибка", "error", details)
            for test in result.unexpectedSuccesses:
                row(test, "Неожиданный успех", "error")
            for test, reason in result.skipped:
                row(test, "Пропущен", "skip", reason)
            for test, _ in result.expectedFailures:
                row(test, "Ожидаемая ошибка", "skip")
            for test in result.passed:
                row(test, "Пройден", "ok")
        except Exception as exc:
            summary.config(text="Не удалось запустить автотесты")
            report.insert("end", str(exc), "error")
        finally:
            report.config(state="disabled")

    def _strat_block(self, parent):
        """@brief Создаёт элементы выбора стратегий.

        @param parent Родительский контейнер Tkinter.
        """
        f = tk.LabelFrame(parent, text="Стратегии")
        f.pack(fill="x", pady=6)
        row = tk.Frame(f)
        row.pack(anchor="w", padx=6, pady=4)
        for s in STRATEGY_ORDER:
            tk.Checkbutton(row, text=s, variable=self.strat_sel[s]).pack(side="left", padx=8)

    def _boids_block(self, parent):
        """@brief Предлагает варианты включения стайного движения.

        @param parent Родительский контейнер Tkinter.
        """
        f = tk.LabelFrame(parent, text="Boids")
        f.pack(fill="x", pady=6)
        row = tk.Frame(f)
        row.pack(anchor="w", padx=6, pady=4)
        for mode in ("выкл", "перебор", "вкл"):
            tk.Radiobutton(row, text=mode, value=mode, variable=self.boids_mode).pack(side="left", padx=8)

    def _range_row(self, parent, label, lo_var, hi_var, unit="шт"):
        """@brief Размещает поля нижней и верхней границ диапазона.

        @param parent Родительский контейнер Tkinter.
        @param label Подпись поля.
        @param lo_var Переменная нижней границы.
        @param hi_var Переменная верхней границы.
        @param unit Единица измерения.
        """
        row = tk.Frame(parent)
        row.pack(anchor="w", fill="x", pady=3)
        tk.Label(row, text=label, width=20, anchor="w").pack(side="left")

        def make_ctrl(var, other_var, is_lo):
            """@brief Создаёт поле границы и кнопки изменения значения.

            @param var Изменяемое поле.
            @param other_var Поле противоположной границы.
            @param is_lo Признак нижней границы.
            """
            tk.Button(row, text="−", width=2, command=lambda: self._inc_dec(var, other_var, is_lo, -1)).pack(
                side="left")
            tk.Entry(row, textvariable=var, width=5, justify="center", state="readonly").pack(side="left", padx=2)
            tk.Button(row, text="+", width=2, command=lambda: self._inc_dec(var, other_var, is_lo, 1)).pack(side="left")

        tk.Label(row, text="от").pack(side="left")
        make_ctrl(lo_var, hi_var, True)
        tk.Label(row, text="до").pack(side="left", padx=(10, 0))
        make_ctrl(hi_var, lo_var, False)
        tk.Label(row, text=unit, fg="gray").pack(side="left", padx=6)

    def _inc_dec(self, var, other_var, is_lo, delta):
        """@brief Сдвигает границу диапазона с учётом парного поля.

        @param var Изменяемое поле.
        @param other_var Поле противоположной границы.
        @param is_lo Признак нижней границы.
        @param delta Величина изменения.
        """
        new_v = var.get() + delta
        other_v = other_var.get()
        if is_lo:
            if new_v > other_v: return
            var.set(max(1, new_v))
        else:
            if new_v < other_v: return
            var.set(new_v)

    def _seed_row(self, parent, label, count_var, mode_var):
        """@brief Размещает настройки количества и режима выбора начальных значений.

        @param parent Родительский контейнер Tkinter.
        @param label Подпись поля.
        @param count_var Поле количества значений.
        @param mode_var Режим выбора значений.
        """
        row = tk.Frame(parent)
        row.pack(anchor="w", fill="x", pady=3)
        tk.Label(row, text=label, width=20, anchor="w").pack(side="left")
        tk.Button(row, text="−", width=2, command=lambda: count_var.set(max(1, count_var.get() - 1))).pack(side="left")
        tk.Entry(row, textvariable=count_var, width=5, justify="center", state="readonly").pack(side="left", padx=2)
        tk.Button(row, text="+", width=2, command=lambda: count_var.set(count_var.get() + 1)).pack(side="left")
        tk.Label(row, text="   ").pack(side="left")
        for mode in ("от 0", "случайно"):
            tk.Radiobutton(row, text=mode, value=mode, variable=mode_var).pack(side="left", padx=6)

    def _spec_block(self, parent):
        """@brief Создаёт поля диапазонов дополнительных параметров модели.

        @param parent Родительский контейнер Tkinter.
        """
        tk.Frame(parent, height=2, bg="black").pack(fill="x", pady=(10, 4))
        f = tk.LabelFrame(parent, text="Спец. параметры")
        f.pack(fill="x", pady=4)
        for k in EXPERIMENT_PARAMS:
            row = tk.Frame(f)
            row.pack(anchor="w", fill="x", pady=2)
            tk.Label(row, text=SPEC_LABELS.get(k, k), width=16, anchor="w").pack(side="left")

            step = SPEC_STEPS.get(k, 1.0)
            lo_lim, hi_lim = LIMITS.get(k, (0, 100))

            def make_num(var, other_var, is_lo, st=step, lmin=lo_lim, lmax=hi_lim):
                """@brief Формирует числовое поле с шагом и ограничениями данного параметра.

                @param var Изменяемое поле.
                @param other_var Поле противоположной границы.
                @param is_lo Признак нижней границы.
                @param st Шаг параметра.
                @param lmin Допустимый минимум.
                @param lmax Допустимый максимум.
                """
                tk.Button(row, text="−", width=2,
                          command=lambda: self._spec_inc_dec(var, other_var, is_lo, -st, lmin, lmax)).pack(side="left")
                tk.Entry(row, textvariable=var, width=6, justify="center", state="readonly").pack(side="left", padx=2)
                tk.Button(row, text="+", width=2,
                          command=lambda: self._spec_inc_dec(var, other_var, is_lo, st, lmin, lmax)).pack(side="left")

            tk.Label(row, text="от").pack(side="left")
            make_num(self.spec_lo[k], self.spec_hi[k], True)
            tk.Label(row, text="до").pack(side="left", padx=(10, 0))
            make_num(self.spec_hi[k], self.spec_lo[k], False)
            tk.Label(row, text=f"[{lo_lim}..{hi_lim}]", fg="gray").pack(side="left", padx=6)

    def _spec_inc_dec(self, var, other_var, is_lo, delta, min_lim, max_lim):
        """@brief Изменяет границу параметра в допустимых пределах.

        @param var Изменяемое поле.
        @param other_var Поле противоположной границы.
        @param is_lo Признак нижней границы.
        @param delta Величина изменения.
        @param min_lim Нижний предел.
        @param max_lim Верхний предел.
        """
        new_v = round(var.get() + delta, 4)
        other_v = other_var.get()
        if is_lo:
            if new_v > other_v or new_v < min_lim: return
        else:
            if new_v < other_v or new_v > max_lim: return
        var.set(new_v)

    def _count_combinations(self):
        """@brief Подсчитывает объём серии по выбранным настройкам.

        @return Число комбинаций или ноль при ошибке ввода.
        """
        try:
            strategies = [s for s in STRATEGY_ORDER if self.strat_sel[s].get()]
            if not strategies: return 0
            bm = self.boids_mode.get()
            boids_modes = ([False, True] if bm == "перебор" else ([True] if bm == "вкл" else [False]))
            nd_vals = list(range(self.nd_lo.get(), self.nd_hi.get() + 1))
            nt_vals = list(range(self.nt_lo.get(), self.nt_hi.get() + 1))

            # Учитываем горы в спецпараметрах
            spec_mult = 1
            for k in EXPERIMENT_PARAMS:
                lo, hi = self.spec_lo[k].get(), self.spec_hi[k].get()
                spec_mult *= max(1, len(_values_from_range(lo, hi, SPEC_STEPS.get(k, 1.0))))

            # Новое: сиды гор и сиды целей
            seeds_mult = self.seeds_t.get() * self.seeds_m.get()

            return len(strategies) * len(boids_modes) * len(nd_vals) * len(nt_vals) * spec_mult * seeds_mult
        except Exception:
            return 0

    def _show_metrics(self):
        """@brief Открывает форму настройки теста метрик."""
        self.state = "metrics"
        self._clear()
        self.root.geometry("650x800")

        form = tk.Frame(self.root)
        form.pack(fill="both", expand=True, padx=10, pady=10)

        self._strat_block(form)
        self._boids_block(form)
        self._range_row(form, "Число дронов", self.nd_lo, self.nd_hi)
        self._range_row(form, "Число целей", self.nt_lo, self.nt_hi)
        self._seed_row(form, "Сиды целей (N)", self.seeds_t, self.seed_mode_t)
        self._seed_row(form, "Сиды гор (N)", self.seeds_m, self.seed_mode_m)
        self._spec_block(form)

        var = tk.StringVar()

        def update_lbl(*_):
            """@brief Обновляет оценку числа запусков при изменении настроек.

            @param _ Служебные аргументы Tkinter.
            """
            var.set(f"Комбинаций: {self._count_combinations()}")

        var.set(f"Комбинаций: {self._count_combinations()}")

        for v in list(self.strat_sel.values()) + [self.boids_mode, self.nd_lo, self.nd_hi, self.nt_lo, self.nt_hi,
                                                  self.seeds_t, self.seeds_m] + list(self.spec_lo.values()) + list(
                self.spec_hi.values()):
            v.trace_add("write", update_lbl)

        footer = tk.Frame(self.root)
        footer.pack(side="bottom", fill="x", padx=10, pady=10)
        tk.Label(footer, textvariable=var, font=("Consolas", 12, "bold")).pack(side="left")
        tk.Button(footer, text="Назад", width=14, command=self._show_menu).pack(side="right", padx=4)
        tk.Button(footer, text="Запустить", width=14, command=self._start_metrics).pack(side="right", padx=4)

    def _start_metrics(self):
        """@brief Готовит матрицу запусков и запускает тест метрик."""
        strategies = [s for s in STRATEGY_ORDER if self.strat_sel[s].get()]
        if not strategies:
            messagebox.showwarning("Нет стратегий", "Выбери хотя бы одну стратегию.")
            return
        bm = self.boids_mode.get()
        boids_modes = ([False, True] if bm == "перебор" else ([True] if bm == "вкл" else [False]))
        nd_vals = list(range(self.nd_lo.get(), self.nd_hi.get() + 1))
        nt_vals = list(range(self.nt_lo.get(), self.nt_hi.get() + 1))

        # Генерируем списки сидов
        n_st = self.seeds_t.get()
        seeds_t_list = random.sample(range(0, 100000), n_st) if self.seed_mode_t.get() == "случайно" else list(
            range(0, n_st))

        n_sm = self.seeds_m.get()
        seeds_m_list = random.sample(range(0, 100000), n_sm) if self.seed_mode_m.get() == "случайно" else list(
            range(0, n_sm))

        spec_values = {}
        for k in EXPERIMENT_PARAMS:
            lo, hi = self.spec_lo[k].get(), self.spec_hi[k].get()
            spec_values[k] = _values_from_range(lo, hi, SPEC_STEPS.get(k, 1.0))

        opts = {
            "strategies": strategies,
            "boids_modes": boids_modes,
            "n_drones_values": nd_vals,
            "n_targets_values": nt_vals,
            "seeds_targets": seeds_t_list,
            "seeds_mountains": seeds_m_list,
            "mountain_pct_values": spec_values.pop("mountain_pct"),  # Вынимаем отдельно
            "spec_values": spec_values,  # Остальные спецпараметры
        }
        matrix = build_matrix(opts)
        if not matrix:
            messagebox.showwarning("Пустая матрица", "0 комбинаций.")
            return

        out_dir = filedialog.askdirectory(
            initialdir=os.path.abspath(RESULTS_DIR),
            title="Куда сохранять CSV и графики?"
        )
        if not out_dir:
            return
        os.makedirs(out_dir, exist_ok=True)
        self.current_out_dir = out_dir

        raw_path = os.path.join(out_dir, "raw.csv")
        if os.path.exists(raw_path):
            os.remove(raw_path)

        self._start_run(matrix, raw_path, is_scale=False)

    def _show_scale(self):
        """@brief Открывает параметры теста масштабируемости."""
        self.state = "scale"
        self._clear()
        self.root.geometry("400x250")

        tk.Label(self.root, text="Тест масштабируемости (Лаг)", font=("Consolas", 14, "bold")).pack(pady=10)
        tk.Label(self.root, text="Дронов: 3 – 15\nЦелей: 15\nГор: 0%\nСид: 1").pack(pady=5)

        row = tk.Frame(self.root)
        row.pack(fill="x", padx=20, pady=10)
        tk.Label(row, text="Картинка:").pack(side="left")
        tk.Entry(row, textvariable=self.lag_out_path, width=35).pack(side="left", padx=4)
        tk.Button(row, text="Обзор…", command=lambda: self._choose_lag_path()).pack(side="left")

        footer = tk.Frame(self.root)
        footer.pack(side="bottom", fill="x", padx=10, pady=10)
        tk.Button(footer, text="Назад", width=14, command=self._show_menu).pack(side="right", padx=4)
        tk.Button(footer, text="Запустить", width=14, command=self._start_scale).pack(side="right", padx=4)

    def _choose_lag_path(self):
        """@brief Предлагает выбрать путь сохранения графика масштабируемости."""
        try:
            p = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("PNG", "*.png")],
                                             initialdir=RESULTS_DIR, initialfile="fig_lag.png")
            if p: self.lag_out_path.set(p)
        except Exception:
            pass

    def _start_scale(self):
        """@brief Формирует серию для оценки зависимости времени расчёта от размера роя."""
        nd_vals = list(range(3, 16))
        matrix = []
        for n in nd_vals:
            params = dict(DEFAULTS)
            params.update(strategy="random", use_boids=False, n_drones=n, n_targets=15,
                          seed_targets="0", seed_mountains="0", mountain_pct=0,
                          p_fail=0.0, quarantine=0.0)
            matrix.append(params)

        raw_path = os.path.abspath(os.path.join(RESULTS_DIR, "raw_lag.csv"))
        if os.path.exists(raw_path): os.remove(raw_path)

        self._start_run(matrix, raw_path, is_scale=True)

    def _start_run(self, matrix, raw_path, is_scale):
        """@brief Запускает серию в фоновом потоке и открывает индикатор выполнения.

        @param matrix Список конфигураций запуска.
        @param raw_path Путь к CSV отдельных запусков.
        @param is_scale Признак теста масштабируемости.
        """
        self.current_raw_path = raw_path
        self.stop_flag.clear()
        self.progress_done = 0
        self.progress_total = len(matrix)
        self.progress_error = None
        self.progress_finished = False

        self._clear()
        self.root.geometry("400x180")

        self.pb = ttk.Progressbar(self.root, orient="horizontal", mode="determinate", maximum=100, length=350)
        self.pb.pack(pady=20)
        self.progress_label = tk.Label(self.root, text="0 / 0 (0.0%)", font=("Consolas", 12, "bold"))
        self.progress_label.pack(pady=2)
        self.current_label = tk.Label(self.root, text="", fg="gray")
        self.current_label.pack(pady=2)

        footer = tk.Frame(self.root)
        footer.pack(side="bottom", fill="x", padx=10, pady=10)
        tk.Button(footer, text="Стоп", width=14, command=lambda: self.stop_flag.set()).pack()

        def cb(done, total, params):
            """@brief Сохраняет число завершённых запусков и описание текущей конфигурации.

            @param done Число выполненных запусков.
            @param total Общее число запусков.
            @param params Параметры симуляции.
            """
            self.progress_done = done
            self.progress_total = total
            self.progress_current = f"{params['strategy']} boids={params['use_boids']} N={params['n_drones']} seed_t={params['seed_targets']}"

        def work():
            """@brief Выполняет серию и передаёт признак завершения или ошибку интерфейсу."""
            try:
                run_batch(matrix, raw_path, cb, lambda: self.stop_flag.is_set())
                self.progress_done = self.progress_total
            except Exception as ex:
                self.progress_error = str(ex)
            finally:
                self.progress_finished = True

        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()
        self._poll_progress(is_scale)

    def _poll_progress(self, is_scale):
        """@brief Обновляет индикатор и планирует следующий опрос фонового потока.

        @param is_scale Признак теста масштабируемости.
        """
        if self.state != "progress" and getattr(self, "pb", None) is None: return
        pct = (self.progress_done / self.progress_total * 100) if self.progress_total else 0
        self.pb["value"] = pct
        self.progress_label.config(text=f"{self.progress_done} / {self.progress_total} ({pct:.1f}%)")
        self.current_label.config(text=self.progress_current)

        if self.progress_finished:
            self._post_progress(is_scale)
            return
        self.root.after(100, lambda: self._poll_progress(is_scale))

    def _post_progress(self, is_scale):
        """@brief Обрабатывает результаты серии, строит графики и показывает итог или ошибку.

        @param is_scale Признак теста масштабируемости.
        """
        if self.progress_error is None:
            try:
                if is_scale:
                    plot_lag(self.current_raw_path, self.lag_out_path.get())
                else:
                    out_dir = getattr(self, "current_out_dir", RESULTS_DIR)
                    summary_path = os.path.join(out_dir, "summary.csv")
                    make_summary(self.current_raw_path, summary_path)
                    plot_metrics(summary_path, out_dir)
                    plot_resilience(summary_path, out_dir)
            except Exception as ex:
                self.progress_error = str(ex)

        self.state = "result"
        self._clear()
        self.root.geometry("450x250")

        tk.Label(self.root, text="Готово", font=("Consolas", 16, "bold")).pack(pady=10)
        if self.progress_error:
            tk.Label(self.root, text=f"Ошибка: {self.progress_error}", fg="red", wraplength=400).pack(pady=5)
        else:
            if is_scale:
                tk.Label(self.root, text=f"График сохранен:\n{self.lag_out_path.get()}").pack(pady=5)
            else:
                tk.Label(self.root, text=f"CSV и графики сохранены в: {RESULTS_DIR}").pack(pady=5)

        footer = tk.Frame(self.root)
        footer.pack(side="bottom", fill="x", padx=10, pady=10)
        tk.Button(footer, text="Выход", width=14, command=self.root.destroy).pack(side="right", padx=4)
        tk.Button(footer, text="Ещё раз", width=14, command=self._show_menu).pack(side="right", padx=4)


def run_window():
    """@brief Создаёт главное окно экспериментов и запускает цикл обработки событий."""
    root = tk.Tk()
    app = ExperimentApp(root)
    root.mainloop()
