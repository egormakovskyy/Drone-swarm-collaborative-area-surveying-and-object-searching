"""@file
@brief Выполнение отдельного запуска серии экспериментов без отрисовки.
"""

# experiments/sim.py
import math
import random
import config as C
from world import World
from drone import Drone
from strategies import STRATEGIES


def _parse_seed(s):
    """@brief Преобразует начальное значение генератора в число.

    @param s Текстовое значение.
    @return Целое число или None для автоматического выбора.
    """
    if s == "" or s is None:
        return None
    try:
        return int(s)
    except ValueError:
        return None


def build_scene(applied_params, seed_targets=None, seed_mountains=None):
    """@brief Формирует сцену с приоритетом явно переданных начальных значений генераторов.

    @param applied_params Применённые настройки симуляции.
    @param seed_targets Начальное значение генератора целей.
    @param seed_mountains Начальное значение генератора гор.
    @return Пара из среды и списка дронов.
    """
    Drone._next_id = 0

    # Используем переданные сиды, если они есть (для детерминизма в экспериментах)
    t_seed = seed_targets if seed_targets is not None else _parse_seed(applied_params.get("seed_targets", ""))
    m_seed = seed_mountains if seed_mountains is not None else _parse_seed(applied_params.get("seed_mountains", ""))

    world = World(seed=t_seed, params=dict(applied_params), mountain_seed=m_seed)

    rng = random.Random(t_seed if t_seed is not None else 0)
    n = applied_params["n_drones"]
    drones = []
    for i in range(n):
        sector_angle = (2 * math.pi * i / n) - math.pi / 2
        sector_span = 2 * math.pi / n
        drones.append(Drone(C.WORLD_W / 2, C.WORLD_H / 2,
                            random.Random(rng.random()),
                            sector_angle=sector_angle,
                            sector_span=sector_span))

    world.generate_mountains(applied_params.get("mountain_pct", 0))
    world.spawn_targets(applied_params["n_targets"])
    return world, drones


def run_headless(params, dt=C.DT):
    """@brief Выполняет один эксперимент без графического интерфейса.

    @details Проверяет отказы, обновляет положение и наблюдения дронов, в режиме zones
    проводит обмен картами. Останавливает расчёт при завершении миссии или исчерпании
    лимита времени.

    @param params Параметры симуляции.
    @param dt Шаг модельного времени в секундах.
    @return Словарь параметров, причины завершения и измеренных показателей.
    """
    world, drones = build_scene(params)
    strategy_fn = STRATEGIES[params["strategy"]]
    comm_timer = 0.0

    while not world.finished and world.sim_time < C.SAFETY_TIMEOUT:
        world.sim_time += dt
        if world.sim_time > params["quarantine"]:
            for d in drones:
                if d.alive and world.rng_fail.random() < params["p_fail"] * dt:
                    d.alive = False

        for d in drones:
            if not d.alive:
                continue
            strategy_fn(d, world, drones, dt, use_boids=params["use_boids"])
            d.sense(world)

        comm_timer += dt
        if params["strategy"] == "zones" and comm_timer >= params["comm_interval"]:
            comm_timer = 0.0
            alive = [d for d in drones if d.alive]
            for i in range(len(alive)):
                for j in range(i + 1, len(alive)):
                    a, b = alive[i], alive[j]
                    if math.hypot(a.x - b.x, a.y - b.y) <= params["comm_radius"] \
                            and world.los(a.x, a.y, b.x, b.y):
                        a.merge_map(b.map)
                        b.merge_map(a.map)
                        a.merge_mountains(b.mtn_cells)
                        b.merge_mountains(a.mtn_cells)
                        a.merge_targets(b.known_targets)
                        b.merge_targets(a.known_targets)

        world.check_targets(drones)
        if not world.any_alive(drones):
            world.finished = True
            world.finish_reason = "all_dead"

    if not world.finished:
        world.finished = True
        world.finish_reason = "safety_timeout"

    covered = sum(1 for cy in range(C.GRID_H) for cx in range(C.GRID_W) if world.covered[cy][cx])
    coverage_pct = covered / (C.GRID_W * C.GRID_H)
    alive_at_end = sum(1 for d in drones if d.alive)
    alive_frac = alive_at_end / max(1, len(drones))

    return {
        "strategy": params["strategy"],
        "use_boids": params["use_boids"],
        "n_drones": params["n_drones"],
        "n_targets": params["n_targets"],
        "mountain_pct": params["mountain_pct"],
        "seed_mountains": params["seed_mountains"],
        "seed_targets": params["seed_targets"],
        "speed": params["speed"],
        "sensor": params["sensor"],
        "comm_radius": params["comm_radius"],
        "comm_interval": params["comm_interval"],
        "p_fail": params["p_fail"],
        "quarantine": params["quarantine"],
        "finish_reason": world.finish_reason,
        "sim_time": world.sim_time,
        "coverage_pct": coverage_pct,
        "alive_frac": alive_frac,
        "total_distance": world.total_distance,
        "distance_per_sec": world.total_distance / world.sim_time if world.sim_time > 0 else 0.0,
    }