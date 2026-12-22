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
from experiments.make_plots import plot_metrics, plot_lag, plot_lag_gui, plot_resilience

RESULTS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "results"))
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
    if step <= 0:
        return [lo]
    if hi < lo:
        lo, hi = hi, lo
    vals = []
    v = lo
    for _ in range(10000):
        if v > hi + 1e-9:
            break
        vals.append(round(v, 6))
        v += step
    return vals or [lo]


class LogicTestResult(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.passed = []

    def addSuccess(self, test):
        super().addSuccess(test)
        self.passed.append(test)


class ExperimentApp:
    def __init__(self, root):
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

        self.seeds_t = tk.IntVar(value=10)
        self.seed_mode_t = tk.StringVar(value="от 0")
        self.seeds_m = tk.IntVar(value=1)
        self.seed_mode_m = tk.StringVar(value="от 0")

        self.spec_lo = {}
        self.spec_hi = {}
        for k in EXPERIMENT_PARAMS:
            default_val = DEFAULTS[k]
            if k == "mountain_pct":
                default_val = 0
            self.spec_lo[k] = tk.DoubleVar(value=default_val)
            self.spec_hi[k] = tk.DoubleVar(value=default_val)

        os.makedirs(RESULTS_DIR, exist_ok=True)
        self.lag_out_path = tk.StringVar(
            value=os.path.abspath(os.path.join(RESULTS_DIR, "fig_lag.png"))
        )
        self._show_menu()

    def _clear(self):
        for w in self.root.winfo_children():
            w.destroy()

    def _show_menu(self):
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

    # ---------- GUI-замер лага (pygame) ----------
    def _run_gui_lag(self):
        """@brief Открывает pygame-окно и меряет лаг sim/wall при N=3..15.

        @details Отрисовка каждый шаг, FPS=60, по 5 с на N. Пишет
        results/raw_lag_gui.csv. Возвращает путь к CSV или None.
        """
        import math, random, time, csv
        import pygame
        import config as C
        from world import World
        from drone import Drone
        from strategies import STRATEGIES
        from render import Window, MapRenderer, Fonts

        os.makedirs(RESULTS_DIR, exist_ok=True)
        raw_path = os.path.join(RESULTS_DIR, "raw_lag_gui.csv")
        if os.path.exists(raw_path):
            os.remove(raw_path)

        def parse_seed(s):
            if s == "" or s is None:
                return None
            try:
                return int(s)
            except ValueError:
                return None

        def build_scene(params):
            Drone._next_id = 0
            t_seed = parse_seed(params.get("seed_targets", ""))
            m_seed = parse_seed(params.get("seed_mountains", ""))
            world = World(seed=t_seed, params=dict(params), mountain_seed=m_seed)
            rng = random.Random(t_seed if t_seed is not None else 0)
            n = params["n_drones"]
            drones = []
            for i in range(n):
                sa = (2 * math.pi * i / n) - math.pi / 2
                ss = 2 * math.pi / n
                drones.append(Drone(
                    C.WORLD_W / 2, C.WORLD_H / 2,
                    random.Random(rng.random()),
                    sector_angle=sa, sector_span=ss,
                ))
            world.generate_mountains(params.get("mountain_pct", 0))
            world.spawn_targets(params["n_targets"])
            return world, drones

        window = Window()
        fonts = Fonts()
        renderer = MapRenderer(fonts, window.layout)
        clock = pygame.time.Clock()

        rows = []
        with open(raw_path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=[
                "n_drones", "sim_time", "wall_time", "ratio_sim_wall",
                "steps", "fps_actual", "finish_reason"])
            w.writeheader()
            for n in range(3, 16):
                params = dict(C.DEFAULTS)
                params.update(
                    strategy="random", use_boids=False,
                    n_drones=n, n_targets=15,
                    seed_targets="0", seed_mountains="0",
                    mountain_pct=0, p_fail=0.0, quarantine=0.0,
                )
                world, drones = build_scene(params)
                strategy_fn = STRATEGIES[params["strategy"]]
                t0 = time.perf_counter()
                sim0 = world.sim_time
                steps = 0
                aborted = False
                while not world.finished and world.sim_time < C.SAFETY_TIMEOUT:
                    world.sim_time += C.DT
                    for d in drones:
                        if not d.alive:
                            continue
                        strategy_fn(d, world, drones, C.DT, use_boids=params["use_boids"])
                        d.sense(world)
                    world.check_targets(drones)
                    if not world.any_alive(drones):
                        world.finished = True
                        world.finish_reason = "all_dead"

                    for e in pygame.event.get():
                        if e.type == pygame.QUIT:
                            aborted = True
                            break
                    if aborted:
                        break
                    window.refresh()
                    renderer.reflow(window.layout)
                    renderer.draw(
                        screen=window.canvas, world=world, drones=drones,
                        params=params, selected=None, view=None,
                        layers={"grid": False, "sectors": False,
                                "links": False, "sensor": False},
                    )
                    window.present()
                    clock.tick(60)
                    steps += 1
                    if time.perf_counter() - t0 >= 5.0:
                        break
                if aborted:
                    break
                wall = time.perf_counter() - t0
                sim = world.sim_time - sim0
                ratio = sim / wall if wall > 0 else 0.0
                row = {
                    "n_drones": n,
                    "sim_time": f"{sim:.4f}",
                    "wall_time": f"{wall:.4f}",
                    "ratio_sim_wall": f"{ratio:.4f}",
                    "steps": steps,
                    "fps_actual": f"{(steps / wall if wall > 0 else 0.0):.1f}",
                    "finish_reason": world.finish_reason or "run_limit",
                }
                w.writerow(row)
                f.flush()
                rows.append(row)

        pygame.quit()
        return raw_path if rows else None

    def _strat_block(self, parent):
        f = tk.LabelFrame(parent, text="Стратегии")
        f.pack(fill="x", pady=6)
        row = tk.Frame(f)
        row.pack(anchor="w", padx=6, pady=4)
        for s in STRATEGY_ORDER:
            tk.Checkbutton(row, text=s, variable=self.strat_sel[s]).pack(side="left", padx=8)

    def _boids_block(self, parent):
        f = tk.LabelFrame(parent, text="Boids")
        f.pack(fill="x", pady=6)
        row = tk.Frame(f)
        row.pack(anchor="w", padx=6, pady=4)
        for mode in ("выкл", "перебор", "вкл"):
            tk.Radiobutton(row, text=mode, value=mode, variable=self.boids_mode).pack(side="left", padx=8)

    def _range_row(self, parent, label, lo_var, hi_var, unit="шт"):
        row = tk.Frame(parent)
        row.pack(anchor="w", fill="x", pady=3)
        tk.Label(row, text=label, width=20, anchor="w").pack(side="left")

        def make_ctrl(var, other_var, is_lo):
            tk.Button(row, text="−", width=2,
                      command=lambda: self._inc_dec(var, other_var, is_lo, -1)).pack(side="left")
            tk.Entry(row, textvariable=var, width=5, justify="center", state="readonly").pack(side="left", padx=2)
            tk.Button(row, text="+", width=2,
                      command=lambda: self._inc_dec(var, other_var, is_lo, 1)).pack(side="left")

        tk.Label(row, text="от").pack(side="left")
        make_ctrl(lo_var, hi_var, True)
        tk.Label(row, text="до").pack(side="left", padx=(10, 0))
        make_ctrl(hi_var, lo_var, False)
        tk.Label(row, text=unit, fg="gray").pack(side="left", padx=6)

    def _inc_dec(self, var, other_var, is_lo, delta):
        new_v = var.get() + delta
        other_v = other_var.get()
        if is_lo:
            if new_v > other_v:
                return
            var.set(max(1, new_v))
        else:
            if new_v < other_v:
                return
            var.set(new_v)

    def _seed_row(self, parent, label, count_var, mode_var):
        row = tk.Frame(parent)
        row.pack(anchor="w", fill="x", pady=3)
        tk.Label(row, text=label, width=20, anchor="w").pack(side="left")
        tk.Button(row, text="−", width=2,
                  command=lambda: count_var.set(max(1, count_var.get() - 1))).pack(side="left")
        tk.Entry(row, textvariable=count_var, width=5, justify="center", state="readonly").pack(side="left", padx=2)
        tk.Button(row, text="+", width=2,
                  command=lambda: count_var.set(count_var.get() + 1)).pack(side="left")
        tk.Label(row, text="   ").pack(side="left")
        for mode in ("от 0", "случайно"):
            tk.Radiobutton(row, text=mode, value=mode, variable=mode_var).pack(side="left", padx=6)

    def _spec_block(self, parent):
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
        new_v = round(var.get() + delta, 4)
        other_v = other_var.get()
        if is_lo:
            if new_v > other_v or new_v < min_lim:
                return
        else:
            if new_v < other_v or new_v > max_lim:
                return
        var.set(new_v)

    def _count_combinations(self):
        try:
            strategies = [s for s in STRATEGY_ORDER if self.strat_sel[s].get()]
            if not strategies:
                return 0
            bm = self.boids_mode.get()
            boids_modes = ([False, True] if bm == "перебор" else ([True] if bm == "вкл" else [False]))
            nd_vals = list(range(self.nd_lo.get(), self.nd_hi.get() + 1))
            nt_vals = list(range(self.nt_lo.get(), self.nt_hi.get() + 1))
            spec_mult = 1
            for k in EXPERIMENT_PARAMS:
                lo, hi = self.spec_lo[k].get(), self.spec_hi[k].get()
                spec_mult *= max(1, len(_values_from_range(lo, hi, SPEC_STEPS.get(k, 1.0))))
            seeds_mult = self.seeds_t.get() * self.seeds_m.get()
            return len(strategies) * len(boids_modes) * len(nd_vals) * len(nt_vals) * spec_mult * seeds_mult
        except Exception:
            return 0

    def _show_metrics(self):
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
            var.set(f"Комбинаций: {self._count_combinations()}")

        var.set(f"Комбинаций: {self._count_combinations()}")
        for v in list(self.strat_sel.values()) + [self.boids_mode, self.nd_lo, self.nd_hi,
                                                   self.nt_lo, self.nt_hi, self.seeds_t, self.seeds_m] \
                + list(self.spec_lo.values()) + list(self.spec_hi.values()):
            v.trace_add("write", update_lbl)

        footer = tk.Frame(self.root)
        footer.pack(side="bottom", fill="x", padx=10, pady=10)
        tk.Label(footer, textvariable=var, font=("Consolas", 12, "bold")).pack(side="left")
        tk.Button(footer, text="Назад", width=14, command=self._show_menu).pack(side="right", padx=4)
        tk.Button(footer, text="Запустить", width=14, command=self._start_metrics).pack(side="right", padx=4)

    def _start_metrics(self):
        strategies = [s for s in STRATEGY_ORDER if self.strat_sel[s].get()]
        if not strategies:
            messagebox.showwarning("Нет стратегий", "Выбери хотя бы одну стратегию.")
            return
        bm = self.boids_mode.get()
        boids_modes = ([False, True] if bm == "перебор" else ([True] if bm == "вкл" else [False]))
        nd_vals = list(range(self.nd_lo.get(), self.nd_hi.get() + 1))
        nt_vals = list(range(self.nt_lo.get(), self.nt_hi.get() + 1))

        n_st = self.seeds_t.get()
        seeds_t_list = random.sample(range(0, 100000), n_st) if self.seed_mode_t.get() == "случайно" \
            else list(range(0, n_st))
        n_sm = self.seeds_m.get()
        seeds_m_list = random.sample(range(0, 100000), n_sm) if self.seed_mode_m.get() == "случайно" \
            else list(range(0, n_sm))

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
            "mountain_pct_values": spec_values.pop("mountain_pct"),
            "spec_values": spec_values,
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
        self.state = "scale"
        self._clear()
        self.root.geometry("420x220")
        tk.Label(self.root, text="Тест масштабируемости (Лаг)",
                 font=("Consolas", 14, "bold")).pack(pady=10)
        tk.Label(self.root, text="Дронов: 3 – 15\nЦелей: 15\nГор: 0%\nСид: 0\n"
                                  "Откроется окно симуляции; по 5 с на каждое N.").pack(pady=5)
        footer = tk.Frame(self.root)
        footer.pack(side="bottom", fill="x", padx=10, pady=10)
        tk.Button(footer, text="Назад", width=14, command=self._show_menu).pack(side="right", padx=4)
        tk.Button(footer, text="Запустить", width=14, command=self._start_scale).pack(side="right", padx=4)

    def _start_scale(self):
        """@brief Запускает GUI-замер лага: pygame-окно с N=3..15, по 5 с на N."""
        self.current_out_dir = RESULTS_DIR
        os.makedirs(RESULTS_DIR, exist_ok=True)
        self._clear()
        self.root.geometry("420x160")
        tk.Label(self.root, text="Тест масштабируемости (Лаг)",
                 font=("Consolas", 14, "bold")).pack(pady=10)
        tk.Label(self.root, text="Открывается окно симуляции. N: 3 → 15, по 5 с.\n"
                                  "Закройте окно pygame, чтобы прервать.",
                 justify="center").pack(pady=4)
        self.root.update_idletasks()

        def work():
            try:
                raw = self._run_gui_lag()
                if raw is None:
                    self.progress_error = "прервано пользователем"
                else:
                    out_png = os.path.join(RESULTS_DIR, "fig_lag_gui.png")
                    plot_lag_gui(raw, out_png)
            except Exception as ex:
                self.progress_error = str(ex)
            finally:
                self.progress_finished = True

        self.stop_flag.clear()
        self.progress_error = None
        self.progress_finished = False
        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()
        self.root.after(200, self._poll_scale_done)

    def _poll_scale_done(self):
        if self.progress_finished:
            self._post_progress(is_scale=True)
            return
        self.root.after(200, self._poll_scale_done)

    def _start_run(self, matrix, raw_path, is_scale):
        self.current_raw_path = raw_path
        self.stop_flag.clear()
        self.progress_done = 0
        self.progress_total = len(matrix)
        self.progress_error = None
        self.progress_finished = False

        self._clear()
        self.root.geometry("400x180")

        self.pb = ttk.Progressbar(self.root, orient="horizontal", mode="determinate",
                                  maximum=100, length=350)
        self.pb.pack(pady=20)
        self.progress_label = tk.Label(self.root, text="0 / 0 (0.0%)",
                                       font=("Consolas", 12, "bold"))
        self.progress_label.pack(pady=2)
        self.current_label = tk.Label(self.root, text="", fg="gray")
        self.current_label.pack(pady=2)

        footer = tk.Frame(self.root)
        footer.pack(side="bottom", fill="x", padx=10, pady=10)
        tk.Button(footer, text="Стоп", width=14,
                  command=lambda: self.stop_flag.set()).pack()

        def cb(done, total, params):
            self.progress_done = done
            self.progress_total = total
            self.progress_current = (f"{params['strategy']} boids={params['use_boids']} "
                                     f"N={params['n_drones']} seed_t={params['seed_targets']}")

        def work():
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
        if self.state != "progress" and getattr(self, "pb", None) is None:
            return
        pct = (self.progress_done / self.progress_total * 100) if self.progress_total else 0
        self.pb["value"] = pct
        self.progress_label.config(text=f"{self.progress_done} / {self.progress_total} ({pct:.1f}%)")
        self.current_label.config(text=self.progress_current)
        if self.progress_finished:
            self._post_progress(is_scale)
            return
        self.root.after(100, lambda: self._poll_progress(is_scale))

    def _post_progress(self, is_scale):
        if self.progress_error is None:
            try:
                if not is_scale:
                    out_dir = getattr(self, "current_out_dir", RESULTS_DIR)
                    summary_path = os.path.join(out_dir, "summary.csv")
                    make_summary(self.current_raw_path, summary_path)
                    plot_metrics(summary_path, out_dir)
                    plot_resilience(summary_path, out_dir)
            except Exception as ex:
                self.progress_error = str(ex)

        self.state = "result"
        self._clear()
        self.root.geometry("480x250")

        tk.Label(self.root, text="Готово", font=("Consolas", 16, "bold")).pack(pady=10)
        if self.progress_error:
            tk.Label(self.root, text=f"Ошибка: {self.progress_error}",
                     fg="red", wraplength=440).pack(pady=5)
        else:
            if is_scale:
                tk.Label(self.root,
                         text=f"График: {os.path.join(RESULTS_DIR, 'fig_lag_gui.png')}\n"
                              f"CSV: {os.path.join(RESULTS_DIR, 'raw_lag_gui.csv')}").pack(pady=5)
            else:
                out_dir = getattr(self, "current_out_dir", RESULTS_DIR)
                tk.Label(self.root, text=f"CSV и графики сохранены в: {out_dir}").pack(pady=5)

        footer = tk.Frame(self.root)
        footer.pack(side="bottom", fill="x", padx=10, pady=10)
        tk.Button(footer, text="Выход", width=14, command=self.root.destroy).pack(side="right", padx=4)
        tk.Button(footer, text="Ещё раз", width=14, command=self._show_menu).pack(side="right", padx=4)


def run_window():
    root = tk.Tk()
    app = ExperimentApp(root)
    root.mainloop()