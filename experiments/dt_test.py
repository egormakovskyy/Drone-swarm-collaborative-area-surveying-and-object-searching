"""@file
@brief Оценка влияния шага времени на результаты симуляции.
"""

# experiments/dt_test.py
from src import config as C
from src.sim import run_headless

CASES = [
    ("random", False, 3, 2, 0),
    ("stigmergy", False, 5, 2, 1),
    ("zones", False, 6, 2, 2),
    ("zones", True, 8, 2, 3),
    ("stigmergy", True, 10, 2, 4),
]

METRICS = ["sim_time", "coverage_pct", "alive_frac"]


def run_dt_test():
    """@brief Сравнивает время, покрытие и долю действующих дронов при шагах 1/30 и 1/60 с."""
    print("Сравнение dt=1/30 vs dt=1/60\n")
    print(f"{'case':<40}{'metric':<14}{'1/30':>10}{'1/60':>10}{'rel.err%':>12}")
    print("-" * 88)
    worst = 0.0
    for (strat, boids, n, t, seed) in CASES:
        params = dict(C.DEFAULTS)
        params.update(strategy=strat, use_boids=boids, n_drones=n,
                      n_targets=t, seed_targets=str(seed), seed_mountains=str(seed))
        res_fast = run_headless(params, dt=1/30)
        res_slow = run_headless(params, dt=1/60)
        for m in METRICS:
            a = res_fast[m]; b = res_slow[m]
            if b == 0:
                rel = 0.0 if a == 0 else 100.0
            else:
                rel = abs(a - b) / abs(b) * 100.0
            worst = max(worst, rel)
            case = f"{strat}{'+b' if boids else ''} N={n} seed={seed}"
            print(f"{case:<40}{m:<14}{a:>10.4f}{b:>10.4f}{rel:>12.2f}")
    print("-" * 88)
    print(f"Худшая относительная ошибка: {worst:.2f}%")
    if worst < 5.0:
        print("Порог 5% пройден — можно оставить dt=1/30 (USE_DT_HEADLESS_FAST=True)")
    else:
        print("Порог 5% НЕ пройден — поставь USE_DT_HEADLESS_FAST=False")