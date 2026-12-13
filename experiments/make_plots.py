# experiments/make_plots.py
import csv
import os
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

METRICS = [
    ("sim_time_mean", "sim_time_std", "fig_sim_time.png", "Время симуляции (с)"),
    ("coverage_pct_mean", "coverage_pct_std", "fig_coverage.png", "Покрытие территории (%)"),
    ("alive_frac_mean", "alive_frac_std", "fig_alive.png", "Доля выживших дронов"),
]


def load_summary(path):
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _label(strat, boids):
    b = " +boids" if boids.lower() in ("true", "1") else ""
    return f"{strat}{b}"


def plot_metrics(summary_path, out_dir):
    rows = load_summary(summary_path)
    if not rows:
        return
    os.makedirs(out_dir, exist_ok=True)

    by_series = {}
    for r in rows:
        key = (r["strategy"], r["use_boids"])
        by_series.setdefault(key, {})[int(r["n_drones"])] = r
    n_vals = sorted({int(r["n_drones"]) for r in rows})

    for mean_col, std_col, fname, title in METRICS:
        fig, ax = plt.subplots(figsize=(7, 5))
        for (strat, boids), by_n in sorted(by_series.items()):
            xs, ys, es = [], [], []
            for n in n_vals:
                if n in by_n:
                    row = by_n[n]
                    try:
                        m = float(row[mean_col])
                        s = float(row.get(std_col, 0.0))
                    except (ValueError, KeyError):
                        continue
                    xs.append(n);
                    ys.append(m);
                    es.append(s)
            if xs:
                ax.errorbar(xs, ys, yerr=es, marker="o", capsize=3, label=_label(strat, boids))
        ax.set_xlabel("Число дронов")
        ax.set_ylabel(title)
        ax.set_title(title)
        ax.grid(True, alpha=0.3)
        ax.legend(fontsize=8)
        fig.tight_layout()
        fig.savefig(os.path.join(out_dir, fname), dpi=120)
        plt.close(fig)


def plot_lag(raw_path, out_path):
    """Строит график лага. raw_path — это сырые данные (обычно из теста лага)."""
    if not os.path.exists(raw_path):
        return
    with open(raw_path, "r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        return

    # для лага достаточно одной линии (усредняем по всем стратегиям, или берем только zones)
    # для простоты агрегируем по n_drones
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