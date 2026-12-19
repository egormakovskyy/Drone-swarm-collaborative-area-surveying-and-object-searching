import os
import argparse
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm
from scipy.stats import spearmanr

FEATURES_NUM = [
    "n_drones", "n_targets", "mountain_pct",
    "speed", "sensor", "comm_radius", "comm_interval",
    "p_fail", "quarantine",
]
METRICS = ["sim_time", "coverage_pct", "alive_frac", "total_distance"]


def load_raw(path):
    df = pd.read_csv(path)
    for s in ["random", "stigmergy", "zones"]:
        df[f"strategy_{s}"] = (df["strategy"] == s).astype(int)
    df["use_boids"] = df["use_boids"].astype(str).str.lower().isin(["true", "1"]).astype(int)
    return df


def build_feats(df):
    all_feats = list(FEATURES_NUM) + ["strategy_random", "strategy_stigmergy",
                                      "strategy_zones", "use_boids"]
    # исключаем константные признаки
    feats = []
    for f in all_feats:
        col = pd.to_numeric(df[f], errors="coerce")
        if col.nunique() > 1:
            feats.append(f)
    return feats


def spearman_matrix(df, feats, metrics):
    rho = np.zeros((len(feats), len(metrics)))
    for i, f in enumerate(feats):
        for j, m in enumerate(metrics):
            sub = df[[f, m]].apply(pd.to_numeric, errors="coerce").dropna()
            if len(sub) < 3 or sub[f].nunique() <= 1 or sub[m].nunique() <= 1:
                rho[i, j] = np.nan
                continue
            r, _ = spearmanr(sub[f], sub[m])
            rho[i, j] = r
    return rho


def plot_heatmap(rho, feats, metrics):
    fig, ax = plt.subplots(figsize=(8, 6))
    norm = TwoSlopeNorm(vmin=-1.0, vcenter=0.0, vmax=1.0)
    im = ax.imshow(rho, cmap="coolwarm", norm=norm, aspect="auto")
    ax.set_xticks(range(len(metrics)))
    ax.set_xticklabels(metrics, rotation=30, ha="right")
    ax.set_yticks(range(len(feats)))
    ax.set_yticklabels(feats)
    ax.set_title("Корреляция Спирмена: признаки × метрики (шкала −1…+1)")
    for i in range(len(feats)):
        for j in range(len(metrics)):
            v = rho[i, j]
            if not np.isnan(v):
                ax.text(j, i, f"{v:+.2f}", ha="center", va="center", fontsize=8,
                        color="white" if abs(v) > 0.5 else "black")
    cbar = fig.colorbar(im, ax=ax)
    cbar.set_label("ρ (Спирмен)")
    fig.tight_layout()
    plt.show()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default=None)
    args = ap.parse_args()
    raw_path = args.raw or os.path.join(os.path.dirname(__file__), "raw.csv")
    if not os.path.exists(raw_path):
        print("Не найден raw.csv:", raw_path)
        return
    df = load_raw(raw_path)
    feats = build_feats(df)
    for f in feats:
        df[f] = pd.to_numeric(df[f], errors="coerce")
    rho = spearman_matrix(df, feats, METRICS)
    plot_heatmap(rho, feats, METRICS)


if __name__ == "__main__":
    main()