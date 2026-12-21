"""@file
@brief Формирование серий запусков и запись статистики в CSV.
"""

# experiments/runner.py
import csv
import os
import time
import statistics
from src.config import DEFAULTS, EXPERIMENT_PARAMS
from experiments.sim import run_headless

RAW_HEADER = [
    "strategy", "use_boids", "n_drones", "n_targets",
    "seed_targets", "seed_mountains", "mountain_pct",
    "speed", "sensor", "comm_radius", "comm_interval", "p_fail", "quarantine",
    "finish_reason", "sim_time", "coverage_pct", "alive_frac",
    "total_distance", "distance_per_sec", "wall_time"
]

SUMMARY_HEADER = [
    "strategy", "use_boids", "n_drones", "n_targets", "mountain_pct",
    "n_seeds", "n_valid_sim_time",
    "sim_time_mean", "sim_time_std",
    "coverage_pct_mean", "coverage_pct_std",
    "alive_frac_mean", "alive_frac_std",
    "total_distance_mean", "total_distance_std",
    "distance_per_sec_mean", "distance_per_sec_std",
    "wall_time_mean", "wall_time_std"
]


def build_matrix(opts):
    """@brief Перебирает сочетания настроек, стратегий и начальных значений генераторов.

    @param opts Диапазоны настроек и варианты запуска.
    @return Список словарей параметров отдельных запусков.
    """
    strategies = opts["strategies"]
    boids_modes = opts["boids_modes"]
    n_drones_vals = opts["n_drones_values"]
    n_targets_vals = opts["n_targets_values"]
    seeds_t = opts["seeds_targets"]
    seeds_m = opts["seeds_mountains"]
    pct_vals = opts["mountain_pct_values"]

    spec_values = {}
    for key in EXPERIMENT_PARAMS:
        if key == "mountain_pct":
            continue  # горы задаются отдельно через mountain_pct_values
        spec_values[key] = opts.get("spec_values", {}).get(key, [DEFAULTS[key]])

    matrix = []
    for strat in strategies:
        for boids in boids_modes:
            for n in n_drones_vals:
                for t in n_targets_vals:
                    for pct in pct_vals:
                        _cartesian(spec_values, list(spec_values.keys()), {}, matrix,
                                   strat, boids, n, t, pct, seeds_t, seeds_m)
    return matrix


def _cartesian(spec_values, keys, accum, out, strat, boids, n, t, pct, seeds_t, seeds_m):
    """@brief Рекурсивно дополняет список запусков комбинациями параметров и пар начальных значений.

    @param spec_values Варианты значений дополнительных параметров.
    @param keys Оставшиеся ключи для перебора.
    @param accum Текущее сочетание настроек.
    @param out Пополняемый список конфигураций.
    @param strat Название стратегии.
    @param boids Режим стайного движения.
    @param n Число дронов.
    @param t Число целей.
    @param pct Доля гор в процентах.
    @param seeds_t Начальные значения для целей.
    @param seeds_m Начальные значения для гор.
    """
    if not keys:
        # берем декартово произведение сидов гор и сидов целей
        for st in seeds_t:
            for sm in seeds_m:
                params = dict(DEFAULTS)
                params["strategy"] = strat
                params["use_boids"] = boids
                params["n_drones"] = n
                params["n_targets"] = t
                params["mountain_pct"] = pct
                params["seed_targets"] = str(st)
                params["seed_mountains"] = str(sm)
                for k, v in accum.items():
                    params[k] = v
                out.append(params)
        return
    k = keys[0]
    for v in spec_values[k]:
        accum[k] = v
        _cartesian(spec_values, keys[1:], accum, out, strat, boids, n, t, pct, seeds_t, seeds_m)
    accum.pop(k, None)


def run_batch(matrix, out_raw, progress_cb, stop_flag):
    """@brief Выполняет серию и сохраняет каждую завершённую запись в CSV.

    @details Проверяет запрос остановки перед очередным запуском. После записи
    результата уведомляет интерфейс о ходе серии.

    @param matrix Список конфигураций запуска.
    @param out_raw Путь для записи исходных результатов.
    @param progress_cb Обработчик прогресса после каждого запуска.
    @param stop_flag Функция проверки запроса остановки.
    @return Число выполненных запусков.
    """
    os.makedirs(os.path.dirname(out_raw) or ".", exist_ok=True)
    total = len(matrix)

    raw_f = open(out_raw, "w", newline="", encoding="utf-8")
    raw_w = csv.DictWriter(raw_f, fieldnames=RAW_HEADER)
    raw_w.writeheader()

    done = 0
    try:
        for params in matrix:
            if stop_flag():
                break
            t0 = time.perf_counter()
            res = run_headless(params)
            wall = time.perf_counter() - t0

            res["wall_time"] = wall
            raw_w.writerow({k: res.get(k, "") for k in RAW_HEADER})
            raw_f.flush()

            done += 1
            progress_cb(done, total, params)
    finally:
        raw_f.close()
    return done


def make_summary(raw_path, out_summary):
    """@brief Группирует результаты и записывает средние и стандартные отклонения.

    @details Группы определяются стратегией, режимом Boids, числом дронов и целей и
    долей гор. При расчёте модельного времени исключаются остановки по лимиту.

    @param raw_path Путь к CSV отдельных запусков.
    @param out_summary Путь для записи сводной таблицы.
    """
    rows = []
    with open(raw_path, "r", encoding="utf-8") as f:
        r = csv.DictReader(f)
        for row in r:
            rows.append(row)

    groups = {}
    for row in rows:
        key = (row["strategy"], row["use_boids"], row["n_drones"], row["n_targets"], row["mountain_pct"])
        groups.setdefault(key, []).append(row)

    os.makedirs(os.path.dirname(out_summary) or ".", exist_ok=True)
    with open(out_summary, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=SUMMARY_HEADER)
        w.writeheader()
        for key, items in sorted(groups.items()):
            strat, boids, n, t, pct = key

            sim_vals = [float(x["sim_time"]) for x in items if x["finish_reason"] != "safety_timeout"]
            cov_vals = [float(x["coverage_pct"]) for x in items]
            alive_vals = [float(x["alive_frac"]) for x in items]
            wall_vals = [float(x["wall_time"]) for x in items]

            def ms(vals):
                """@brief Форматирует среднее и стандартное отклонение генеральной совокупности.

                @param vals Выборка числовых значений.
                @return Две строки с шестью знаками после запятой или две пустые строки без данных.
                """
                if not vals:
                    return ("", "")
                m = statistics.mean(vals)
                s = statistics.pstdev(vals) if len(vals) > 1 else 0.0
                return (f"{m:.6f}", f"{s:.6f}")

            sm, ss = ms(sim_vals)
            cm, cs = ms(cov_vals)
            am, ass = ms(alive_vals)
            wm, ws = ms(wall_vals)

            dist_vals = [float(x["total_distance"]) for x in items]
            dps_vals = [float(x["distance_per_sec"]) for x in items]
            dm, ds = ms(dist_vals)
            dpsm, dpss = ms(dps_vals)

            w.writerow({
                "strategy": strat, "use_boids": boids,
                "n_drones": n, "n_targets": t, "mountain_pct": pct,
                "n_seeds": len(items),
                "n_valid_sim_time": len(sim_vals),
                "sim_time_mean": sm, "sim_time_std": ss,
                "coverage_pct_mean": cm, "coverage_pct_std": cs,
                "alive_frac_mean": am, "alive_frac_std": ass,
                "wall_time_mean": wm, "wall_time_std": ws,
                "total_distance_mean": dm, "total_distance_std": ds,
                "distance_per_sec_mean": dpsm, "distance_per_sec_std": dpss,
            })