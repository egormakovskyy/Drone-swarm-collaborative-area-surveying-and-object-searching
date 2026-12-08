# config.py — все константы захардкожены (по требованию: без файлов на диск)

WORLD_W = 200.0
WORLD_H = 200.0
CELL_SIZE = 5.0
GRID_W = int(WORLD_W / CELL_SIZE)   # 40
GRID_H = int(WORLD_H / CELL_SIZE)   # 40

DT = 1.0 / 60.0                     # фиксированный шаг симуляции
DRONE_SPEED = 18.0                  # ед/с
SENSOR_RADIUS = 9.0                 # радиус сенсора (обнаружение целей и покрытие)
COMM_RADIUS = 35.0                  # радиус связи
COMM_INTERVAL = 1.0                 # раз в секунду обмен картами
SLOW_RADIUS = 5.0                   # «пробка»
SLOW_FACTOR = 0.5

P_FAIL_PER_SEC = 0.004              # вероятность отказа на секунду на дрона
QUARANTINE_SEC = 10.0               # первые 10 с отказы запрещены

ZONE_REPLAN_INTERVAL = 0.5          # как часто пересчитывать ближайшую неисследованную клетку

FPS = 60
WINDOW_SCALE = 3                    # 200 ед. мира -> 600 px
PANEL_W = 260