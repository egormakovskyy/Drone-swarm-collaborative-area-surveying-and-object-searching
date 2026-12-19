# plot_from_csv.py — строит графики из готового summary.csv (без симуляции)
import csv
import os
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# можно передать путь к summary.csv и каталог для графиков аргументами,
# по умолчанию — summary.csv рядом со скриптом, графики в ./graphs рядом с ним
CSV_PATH = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "summary.csv")
OUT_DIR = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(CSV_PATH), "graphs")

METRICS = [
    ("sim_time_mean", "sim_time_std", "fig_sim_time.png", "Время симуляции (с)"),
    ("coverage_pct_mean", "coverage_pct_std", "fig_coverage.png", "Покрытие территории (%)"),
    ("total_distance_mean", "total_distance_std", "fig_distance.png", "Суммарный путь (ед.)"),
]


def _label(strat, boids):
    b = " +boids" if boids.lower() in ("true", "1") else ""
    return f"{strat}{b}"


def load_summary(path):
    with open(path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def plot_metrics(summary_path, out_dir, mountain_pct=None, n_targets=None):
    rows = load_summary(summary_path)
    if not rows:
        print("Нет данных")
        return
    os.makedirs(out_dir, exist_ok=True)

    if n_targets is not None:
        rows = [r for r in rows
                if abs(float(r.get("n_targets", 0) or 0) - n_targets) < 1e-9]
        if not rows:
            print(f"Нет данных для n_targets = {n_targets}")
            return

    # если mountain_pct не задан — строим графики для каждой плотности гор
    if mountain_pct is None:
        pcts = sorted({float(r.get("mountain_pct", 0) or 0) for r in rows})
    else:
        pcts = [float(mountain_pct)]

    for pct in pcts:
        pct_rows = [r for r in rows
                    if abs(float(r.get("mountain_pct", 0) or 0) - pct) < 1e-9]
        if not pct_rows:
            print("Нет данных для mountain_pct =", pct)
            continue
        # суффикс в имени файла, чтобы графики разных % гор не перезаписывались
        suffix = f"_pct{pct:g}" if len(pcts) > 1 else ""
        _plot_metrics_for_pct(pct, pct_rows, out_dir, suffix)


def _plot_metrics_for_pct(pct, rows, out_dir, suffix):
    # группируем по (strategy, boids, n_drones) и усредняем по n_targets
    groups = {}
    for r in rows:
        key = (r["strategy"], r["use_boids"], int(r["n_drones"]))
        groups.setdefault(key, []).append(r)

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
        out_path = os.path.join(out_dir, f"{stem}{suffix}{ext}")
        fig.savefig(out_path, dpi=120)
        plt.close(fig)
        print("Сохранено:", out_path)

def plot_resilience(summary_path, out_dir):
    """Устойчивость к рельефу: sim_time_mean vs mountain_pct.
    Строится только если mountain_pct варьируется (>1 значения).
    Возвращает True, если график построен."""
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

if __name__ == "__main__":
    plot_metrics(CSV_PATH, OUT_DIR)
    plot_resilience(CSV_PATH, OUT_DIR)