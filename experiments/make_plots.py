"""@file
@brief Построение графиков по исходным и сводным таблицам CSV.
"""

# experiments/make_plots.py
import csv
import os
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

METRICS = [
    ("sim_time_mean", "sim_time_std", "fig_sim_time.png", "Время симуляции (с)"),
    ("coverage_pct_mean", "coverage_pct_std", "fig_coverage.png", "Покрытие территории (%)"),
    ("total_distance_mean", "total_distance_std", "fig_distance.png", "Суммарный путь (ед.)"),
]


def load_summary(path):
    """@brief Читает сводную таблицу в кодировке UTF-8.

    @param path Путь к сводному CSV.
    @return Список словарей по строкам или пустой список при отсутствии файла.
    """
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _label(strat, boids):
    """@brief Формирует подпись серии для легенды.

    @param strat Название стратегии.
    @param boids Режим стайного движения.
    @return Название стратегии с отметкой Boids при включённом режиме.
    """
    b = " +boids" if boids.lower() in ("true", "1") else ""
    return f"{strat}{b}"


def plot_metrics(summary_path, out_dir, mountain_pct=None):
    """@brief Строит графики показателей по уровням гористости.

    @param summary_path Путь к сводному CSV.
    @param out_dir Каталог графиков.
    @param mountain_pct Доля гор в процентах или None для всех уровней.
    """
    rows = load_summary(summary_path)
    if not rows:
        return
    os.makedirs(out_dir, exist_ok=True)

    # если mountain_pct не задан — строим графики для каждой плотности гор
    if mountain_pct is None:
        pcts = sorted({float(r.get("mountain_pct", 0) or 0) for r in rows})
    else:
        pcts = [float(mountain_pct)]

    for pct in pcts:
        pct_rows = [r for r in rows
                    if abs(float(r.get("mountain_pct", 0) or 0) - pct) < 1e-9]
        if not pct_rows:
            return
        # суффикс в имени файла, чтобы графики разных % гор не перезаписывались
        suffix = f"_pct{pct:g}" if len(pcts) > 1 else ""
        _plot_metrics_for_pct(pct, pct_rows, out_dir, suffix)


def _plot_metrics_for_pct(pct, rows, out_dir, suffix):
    """@brief Сохраняет графики зависимости метрик от численности роя для одного уровня гористости.

    @param pct Доля гор в процентах.
    @param rows Строки сводной таблицы.
    @param out_dir Каталог графиков.
    @param suffix Суффикс имени графика.
    """
    # группируем по (strategy, boids, n_drones) и усредняем по n_targets
    groups = {}
    for r in rows:
        key = (r["strategy"], r["use_boids"], int(r["n_drones"]))
        groups.setdefault(key, []).append(r)

    # for каждой (strategy, boids) -> {n: mean_row}
    by_series = {}
    for (strat, boids, n), items in groups.items():
        agg = {}
        for mean_col, std_col, _, _ in METRICS:
            ms = []
            ss = []
            for it in items:
                try:
                    ms.append(float(it[mean_col]))
                    ss.append(float(it.get(std_col, 0.0)))
                except (ValueError, KeyError):
                    pass
            if ms:
                # среднее по n_targets; std берём квадратичное среднее для оценки
                agg[mean_col] = sum(ms) / len(ms)
                agg[std_col] = (sum(s * s for s in ss) / len(ss)) ** 0.5
        by_series.setdefault((strat, boids), {})[n] = agg

    n_vals = sorted({n for by_n in by_series.values() for n in by_n})

    for mean_col, std_col, fname, title in METRICS:
        fig, ax = plt.subplots(figsize=(7, 5))
        for (strat, boids), by_n in sorted(by_series.items()):
            xs, ys = [], []
            for n in n_vals:
                if n in by_n and mean_col in by_n[n]:
                    xs.append(n)
                    ys.append(by_n[n][mean_col])
            if xs:
                ax.plot(xs, ys, marker="o", label=_label(strat, boids))
        ax.set_xlabel("Число дронов")
        ax.set_ylabel(title)
        ax.set_title(f"{title} (% гор: {pct:g}, усреднено по целям)")
        ax.grid(True, alpha=0.3)
        ax.legend(fontsize=8)
        fig.tight_layout()
        stem, ext = os.path.splitext(fname)
        fig.savefig(os.path.join(out_dir, f"{stem}{suffix}{ext}"), dpi=120)
        plt.close(fig)


def plot_lag(raw_path, out_path):
    """@brief Строит зависимость отношения фактического времени к модельному от числа дронов.

    @param raw_path Путь к CSV отдельных запусков.
    @param out_path Путь для сохранения графика.
    """
    if not os.path.exists(raw_path):
        return
    with open(raw_path, "r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        return
    by_n = {}
    for r in rows:
        try:
            n = int(r["n_drones"])
            sim = float(r["sim_time"])
            wall = float(r["wall_time"])
            if sim > 0:
                by_n.setdefault(n, []).append(wall / sim)
        except (ValueError, KeyError):
            continue

    if not by_n:
        return

    xs = sorted(by_n.keys())
    ys = [sum(by_n[n]) / len(by_n[n]) for n in xs]

    fig, ax = plt.subplots(figsize=(7, 5))
    ax.plot(xs, ys, marker="o", color="red")
    ax.set_xlabel("Число дронов")
    ax.set_ylabel("wall / sim (медленнее реального времени в X раз)")
    ax.set_title("Лаг симуляции")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    fig.savefig(out_path, dpi=120)
    plt.close(fig)


def plot_resilience(summary_path, out_dir):
    """@brief Сравнивает среднее время симуляции при разной доле гор.

    @param summary_path Путь к сводному CSV.
    @param out_dir Каталог графиков.
    @return True при сохранении графика, False при недостатке уровней гористости.
    """
    rows = load_summary(summary_path)
    if not rows:
        return False
    pcts = sorted({float(r.get("mountain_pct", 0) or 0) for r in rows})
    if len(pcts) <= 1:
        return False

    # группировка: (strategy, boids) -> {pct: mean(sim_time_mean по n_drones/n_targets)}
    by_series = {}
    for r in rows:
        try:
            pct = float(r.get("mountain_pct", 0) or 0)
            v = float(r["sim_time_mean"])
        except (ValueError, KeyError):
            continue
        key = (r["strategy"], r["use_boids"])
        by_series.setdefault(key, {}).setdefault(pct, []).append(v)

    fig, ax = plt.subplots(figsize=(8, 5))
    for (strat, boids), by_pct in sorted(by_series.items()):
        xs = sorted(by_pct.keys())
        ys = [sum(by_pct[p]) / len(by_pct[p]) for p in xs]
        if len(xs) >= 2 and xs[-1] != xs[0]:
            delta = (ys[-1] - ys[0]) / (xs[-1] - xs[0])
            label = f"{_label(strat, boids)} (Δ {delta:+.2f} с/%)"
        else:
            label = _label(strat, boids)
        ax.plot(xs, ys, marker="o", label=label)
    ax.set_xlabel("Плотность гор, %")
    ax.set_ylabel("Среднее время симуляции (с)")
    ax.set_title("Устойчивость к рельефу: время симуляции vs % гор")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    os.makedirs(out_dir, exist_ok=True)
    fig.savefig(os.path.join(out_dir, "fig_resilience.png"), dpi=120)
    plt.close(fig)
    return True

def plot_lag_gui(raw_path, out_path):
    if not os.path.exists(raw_path):
        return
    with open(raw_path, "r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        return
    xs = [int(r["n_drones"]) for r in rows]
    ys = [float(r["ratio_sim_wall"]) for r in rows]
    fig, ax = plt.subplots(figsize=(7, 5))
    ax.plot(xs, ys, marker="o", color="red", label="sim_time / wall_time (GUI)")
    ax.axhline(1.0, color="gray", linestyle="--", label="реальное время (1×)")
    ax.set_ylim(bottom=0, top=max(ys) * 1.05 if ys else 1.0)
    ax.set_xlabel("Число дронов")
    ax.set_ylabel("Во сколько раз быстрее реального времени")
    ax.set_title("Лаг в GUI-режиме (отрисовка каждый шаг, FPS=60)")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    fig.savefig(out_path, dpi=120)
    plt.close(fig)