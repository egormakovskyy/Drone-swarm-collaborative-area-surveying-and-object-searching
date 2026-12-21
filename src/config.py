"""@file
@brief Размеры карты, шаг модельного времени в секундах и диапазоны настроек.
"""

# config.py
WORLD_W = 200.0
WORLD_H = 200.0
CELL_SIZE = 5.0
GRID_W = int(WORLD_W / CELL_SIZE)
GRID_H = int(WORLD_H / CELL_SIZE)

DT = 1.0 / 60.0
FPS = 60
WINDOW_SCALE = 3

LEFT_W = 305
RIGHT_W = 260

DEFAULTS = {
    "strategy": "random",
    "use_boids": False,
    "n_drones": 5,
    "n_targets": 2,
    "mountain_pct": 10,
    "seed_mountains": "",
    "seed_targets": "",
    "speed": 18.0,
    "sensor": 9.0,
    "comm_radius": 35.0,
    "comm_interval": 1.0,
    "p_fail": 0.004,
    "quarantine": 10.0,
}

LIMITS = {
    "speed":          (5.0, 40.0),
    "sensor":         (5.0, 30.0),
    "comm_radius":    (10.0, 80.0),
    "comm_interval":  (0.2, 5.0),
    "p_fail":         (0.0, 0.05),
    "quarantine":     (0.0, 60.0),
}

TIME_SCALES = [0.25, 0.5, 1, 2, 4, 8, 16]

STRATEGY_ORDER = ["random", "stigmergy", "zones"]

# --- горы ---
MOUNTAIN_PCT_MAX = 40         # максимум покрытия карты горами, %
MOUNTAIN_MIN_CELLS = 12       # размер одной горы (в клетках сетки)
MOUNTAIN_MAX_CELLS = 40
MOUNTAIN_START_CLEAR = 15.0   # радиус вокруг центра карты (точка старта), свободный от гор
TURN_RATE = 6.0   # рад/с — максимальная угловая скорость дрона

EXPERIMENT_PARAMS = ["speed", "sensor", "comm_radius", "comm_interval", "p_fail", "mountain_pct"]
SAFETY_TIMEOUT = 600.0  # Максимальное модельное время одного эксперимента, с