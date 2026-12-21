"""@file
@brief Планирование пути, стратегии поиска и стайное движение.
"""

import math
import config as C
from world import ray_blocked

# --- параметры навигации в присутствии гор ---
REPLAN_PERIOD = 0.25   # с: как часто пересчитывать маршрут
REACH = 2.0            # путевая точка считается достигнутой в этом радиусе
LOOKAHEAD = 10         # на сколько узлов пути вперёд можно «срезать» угол
PATH_MARGIN = 1.5      # запас от известных гор при срезании углов


def _cell_center(cx, cy):
    """@brief Переводит индексы клетки в координаты её центра.

    @param cx Индекс столбца.
    @param cy Индекс строки.
    @return Пара координат в единицах модели.
    """
    return ((cx + 0.5) * C.CELL_SIZE, (cy + 0.5) * C.CELL_SIZE)


def _angle_in_sector(ang, center, span):
    """@brief Проверяет принадлежность направления сектору с учётом перехода через полный оборот.

    @param ang Проверяемый угол в радианах.
    @param center Направление центра сектора в радианах.
    @param span Ширина сектора в радианах.
    @return True для направлений внутри сектора и на границе.
    """
    diff = (ang - center + math.pi) % (2 * math.pi) - math.pi
    return abs(diff) <= span / 2


def _sector_mask(drone):
    """@brief Вычисляет и сохраняет маску сектора дрона.

    @param drone Рассматриваемый дрон.
    @return Булева сетка принадлежности клеток сектору.
    """
    if drone._sector_mask is None:
        mask = [[False] * C.GRID_W for _ in range(C.GRID_H)]
        if drone.sector_angle is not None:
            for cy in range(C.GRID_H):
                for cx in range(C.GRID_W):
                    wx, wy = _cell_center(cx, cy)
                    ang = math.atan2(wy - C.WORLD_H / 2, wx - C.WORLD_W / 2)
                    mask[cy][cx] = _angle_in_sector(ang, drone.sector_angle,
                                                    drone.sector_span)
        drone._sector_mask = mask
    return drone._sector_mask


# ---------------------------------------------------------------- навигация
def _bfs(drone, world):
    """@brief Обходит достижимые клетки поиском в ширину.

    @details Поиск начинается в клетке дрона. Только известные ему горы считаются
    непроходимыми. Предшественники позволяют восстановить кратчайший путь по сетке.

    @param drone Рассматриваемый дрон.
    @param world Модель среды.
    @return Индексы клеток в порядке обхода и массив предшественников.
    """
    W, H = C.GRID_W, C.GRID_H
    mtn = drone.mtn
    sx, sy = world.cell_of(drone.x, drone.y)
    s = sy * W + sx
    parent = [-2] * (W * H)        # -2: не посещена, -1: стартовая
    parent[s] = -1
    order = [s]
    i = 0
    while i < len(order):
        cur = order[i]
        i += 1
        cx = cur % W
        cy = cur // W
        if cx > 0 and parent[cur - 1] == -2 and not mtn[cy][cx - 1]:
            parent[cur - 1] = cur
            order.append(cur - 1)
        if cx < W - 1 and parent[cur + 1] == -2 and not mtn[cy][cx + 1]:
            parent[cur + 1] = cur
            order.append(cur + 1)
        if cy > 0 and parent[cur - W] == -2 and not mtn[cy - 1][cx]:
            parent[cur - W] = cur
            order.append(cur - W)
        if cy < H - 1 and parent[cur + W] == -2 and not mtn[cy + 1][cx]:
            parent[cur + W] = cur
            order.append(cur + W)
    return order, parent


def _build_path(parent, goal):
    """@brief Восстанавливает маршрут по цепочке предшественников.

    @param parent Массив предшественников обхода.
    @param goal Линейный индекс назначения.
    @return Список координат центров клеток в порядке движения.
    """
    cells = []
    i = goal
    while i != -1:
        cells.append(i)
        i = parent[i]
    cells.reverse()
    if len(cells) > 1:
        cells = cells[1:]          # стартовую клетку пропускаем
    W = C.GRID_W
    return [_cell_center(i % W, i // W) for i in cells]


def _clear_line(drone, tx, ty):
    """@brief Проверяет прямой путь с боковым запасом до известных гор.

    @param drone Рассматриваемый дрон.
    @param tx Координата X конечной точки.
    @param ty Координата Y конечной точки.
    @return True, если отрезок свободен.
    """
    x, y = drone.x, drone.y
    dx, dy = tx - x, ty - y
    L = math.hypot(dx, dy)
    g = drone.mtn
    if L < 1e-6:
        return True
    nx = -dy / L * PATH_MARGIN
    ny = dx / L * PATH_MARGIN
    lo_x, hi_x = 0.0, C.WORLD_W
    lo_y, hi_y = 0.0, C.WORLD_H

    def cl(v, lo, hi):
        """@brief Ограничивает значение заданным диапазоном.

        @param v Исходное число.
        @param lo Нижняя граница.
        @param hi Верхняя граница.
        @return Значение внутри закрытого интервала.
        """
        return min(hi, max(lo, v))

    for k in (0.0, 1.0, -1.0):
        ox, oy = nx * k, ny * k
        if ray_blocked(g, cl(x + ox, lo_x, hi_x), cl(y + oy, lo_y, hi_y),
                       cl(tx + ox, lo_x, hi_x), cl(ty + oy, lo_y, hi_y)):
            return False
    return True


def _waypoint(drone, world, dt, pick_goal):
    """@brief Обновляет план движения и выбирает следующую путевую точку.

    @details При перепланировании передаёт функции выбора назначения список достижимых
    клеток в порядке возрастания длины пути.

    @param drone Рассматриваемый дрон.
    @param world Модель среды.
    @param dt Шаг модельного времени в секундах.
    @param pick_goal Функция выбора индекса назначения.
    @return Координаты точки или None при отсутствии маршрута.
    """
    W = C.GRID_W
    drone.replan_t += dt
    stale = (drone.replan_t >= REPLAN_PERIOD
             or drone.plan_version != drone.map_version
             or (drone.goal is not None and
                 (not drone.path or drone.map[drone.goal // W][drone.goal % W])))
    if stale:
        order, parent = _bfs(drone, world)
        goal = pick_goal(order)
        drone.replan_t = 0.0
        drone.plan_version = drone.map_version
        drone.goal = goal
        drone.path = _build_path(parent, goal) if goal is not None else []
    if drone.goal is None:
        return None

    path = drone.path
    while path and math.hypot(path[0][0] - drone.x, path[0][1] - drone.y) < REACH:
        path.pop(0)
    if not path:
        return _cell_center(drone.goal % W, drone.goal // W)
    # срезаем углы: летим к самому дальнему узлу пути, который виден напрямую
    best = 0
    for k in range(1, min(len(path), LOOKAHEAD)):
        if _clear_line(drone, path[k][0], path[k][1]):
            best = k
        else:
            break
    if best:
        del path[:best]
    return path[0]


# ---------------------------------------------------------------- движение
def _steer_to(drone, tx, ty, dt):
    """@brief Поворачивает дрон в сторону путевой точки с учётом шага времени.

    @param drone Рассматриваемый дрон.
    @param tx Координата X конечной точки.
    @param ty Координата Y конечной точки.
    @param dt Шаг модельного времени в секундах.
    """
    desired = math.atan2(ty - drone.y, tx - drone.x)
    diff = (desired - drone.angle + math.pi) % (2 * math.pi) - math.pi
    drone.angle += max(-C.TURN_RATE * dt, min(C.TURN_RATE * dt, diff))


def _neighbors_in_radius(drone, drones, r, world=None):
    """@brief Находит активных соседей в пределах заданного расстояния.

    @param drone Рассматриваемый дрон.
    @param drones Список дронов.
    @param r Радиус поиска в единицах модели.
    @param world Модель среды.
    @return Список соседей с учётом преград, если задана среда.
    """
    out = []
    for d in drones:
        if d is drone or not d.alive:
            continue
        if math.hypot(d.x - drone.x, d.y - drone.y) <= r:
            if world is not None and not world.los(drone.x, drone.y, d.x, d.y):
                continue
            out.append(d)
    return out


def _boids_forces(drone, drones, r_comm, world=None):
    """@brief Рассчитывает совместное влияние соседей по правилам Boids.

    @param drone Рассматриваемый дрон.
    @param drones Список дронов.
    @param r_comm Радиус связи в единицах модели.
    @param world Модель среды.
    @return Компоненты результирующей силы по осям X и Y.
    """
    ax = ay = 0.0
    neigh = _neighbors_in_radius(drone, drones, r_comm, world)
    if not neigh:
        return ax, ay
    cx = sum(d.x for d in neigh) / len(neigh)
    cy = sum(d.y for d in neigh) / len(neigh)
    vx = sum(math.cos(d.angle) for d in neigh) / len(neigh)
    vy = sum(math.sin(d.angle) for d in neigh) / len(neigh)
    ax += (cx - drone.x) * 0.05
    ay += (cy - drone.y) * 0.05
    ax += vx * 0.3
    ay += vy * 0.3
    for d in neigh:
        dist = math.hypot(d.x - drone.x, d.y - drone.y)
        if dist < 8.0 and dist > 1e-6:
            ax -= (d.x - drone.x) / dist * 1.0
            ay -= (d.y - drone.y) / dist * 1.0
    return ax, ay


def _apply_force_to_angle(drone, ax, ay, dt):
    """@brief Корректирует направление полёта по результирующей силе.

    @param drone Рассматриваемый дрон.
    @param ax Компонента силы по оси X.
    @param ay Компонента силы по оси Y.
    @param dt Шаг модельного времени в секундах.
    """
    if abs(ax) + abs(ay) < 1e-9:
        return
    desired = math.atan2(ay, ax)
    diff = (desired - drone.angle + math.pi) % (2 * math.pi) - math.pi
    drone.angle += max(-C.TURN_RATE * dt, min(C.TURN_RATE * dt, diff))


def _move(drone, world, drones, dt, bounce=True):
    """@brief Перемещает дрон на один шаг с учётом границ и препятствий.

    @details При столкновении с горой допускает скольжение вдоль неё. Отражение курса
    зависит от параметра bounce.

    @param drone Рассматриваемый дрон.
    @param world Модель среды.
    @param drones Список дронов.
    @param dt Шаг модельного времени в секундах.
    @param bounce Отражать курс при столкновении.
    """
    p = world.params
    speed = p["speed"]
    slow_r = max(3.0, speed * 0.3)
    for d in drones:
        if d is drone or not d.alive:
            continue
        if math.hypot(d.x - drone.x, d.y - drone.y) < slow_r:
            speed *= 0.5
            break
    nx = drone.x + math.cos(drone.angle) * speed * dt
    ny = drone.y + math.sin(drone.angle) * speed * dt
    if nx < 0: nx = 0; drone.angle = math.pi - drone.angle
    if nx > C.WORLD_W: nx = C.WORLD_W; drone.angle = math.pi - drone.angle
    if ny < 0: ny = 0; drone.angle = -drone.angle
    if ny > C.WORLD_H: ny = C.WORLD_H; drone.angle = -drone.angle

    # Проверяем весь отрезок: длинный шаг может закончиться уже за горой.
    if not world.los(drone.x, drone.y, nx, ny):
        ox, oy = drone.x, drone.y
        free_x = world.los(ox, oy, nx, oy)
        free_y = world.los(ox, oy, ox, ny)
        if free_x and not free_y:               # упёрлись в горизонтальную стену
            ny = oy
            if bounce: drone.angle = -drone.angle
        elif free_y and not free_x:             # упёрлись в вертикальную стену
            nx = ox
            if bounce: drone.angle = math.pi - drone.angle
        elif free_x and free_y:                 # задели угол горы
            ny = oy
            if bounce: drone.angle += math.pi
        else:                                   # лоб в лоб
            nx, ny = ox, oy
            if bounce: drone.angle += math.pi
    world.total_distance += math.hypot(nx - drone.x, ny - drone.y)
    drone.x, drone.y = nx, ny


def _wander(drone, dt):
    """@brief Изменяет курс для свободного блуждания.

    @param drone Рассматриваемый дрон.
    @param dt Шаг модельного времени в секундах.
    """
    if drone.rng.random() < 2.0 * dt:
        drone.angle += drone.rng.uniform(-math.pi, math.pi)


# ---------------------------------------------------------------- стратегии
def random_walk(drone, world, drones, dt, use_boids=False):
    """@brief Выполняет шаг случайного блуждания с возможной поправкой Boids.

    @param drone Рассматриваемый дрон.
    @param world Модель среды.
    @param drones Список дронов.
    @param dt Шаг модельного времени в секундах.
    @param use_boids Учитывать правила стайного движения Boids.
    """
    if drone.rng.random() < 1.5 * dt:
        drone.angle += drone.rng.uniform(-math.pi / 2, math.pi / 2)
    if use_boids:
        ax, ay = _boids_forces(drone, drones, world.params["comm_radius"], world)
        _apply_force_to_angle(drone, ax, ay, dt)
    _move(drone, world, drones, dt)


def stigmergy(drone, world, drones, dt, use_boids=False):
    """@brief Выполняет шаг поиска по меткам соседних аппаратов.

    @details Исключает клетки, выбранные соседями в радиусе сенсора. Перед движением
    учитывает отталкивание от соседей и при необходимости силы Boids.

    @param drone Рассматриваемый дрон.
    @param world Модель среды.
    @param drones Список дронов.
    @param dt Шаг модельного времени в секундах.
    @param use_boids Учитывать правила стайного движения Boids.
    """
    sr = world.params["sensor"]
    neigh = _neighbors_in_radius(drone, drones, sr, world)
    taken = set()
    for d in neigh:
        if d.target_cell is not None:
            taken.add(d.target_cell)
    W = C.GRID_W

    def pick(order):
        """@brief Ищет ближайшую необследованную клетку без метки соседа.

        @param order Индексы клеток в порядке обхода.
        @return Индекс клетки или None.
        """
        # ближайшая (по длине пути) неисследованная клетка, не занятая соседом
        for i in order:
            cx, cy = i % W, i // W
            if drone.map[cy][cx] or (cx, cy) in taken:
                continue
            return i
        return None

    wp = _waypoint(drone, world, dt, pick)
    if drone.goal is not None:
        drone.target_cell = (drone.goal % W, drone.goal // W)
    else:
        drone.target_cell = None
    if wp is not None:
        _steer_to(drone, wp[0], wp[1], dt)
    else:
        _wander(drone, dt)

    # сепарация от соседей в радиусе сенсора
    ax = ay = 0.0
    for d in neigh:
        dist = math.hypot(d.x - drone.x, d.y - drone.y)
        if dist > 1e-6:
            ax -= (d.x - drone.x) / dist * 1.5
            ay -= (d.y - drone.y) / dist * 1.5
    if use_boids:
        bx, by = _boids_forces(drone, drones, world.params["comm_radius"], world)
        ax += bx; ay += by
    _apply_force_to_angle(drone, ax, ay, dt)
    _move(drone, world, drones, dt, bounce=(wp is None))


def zones(drone, world, drones, dt, use_boids=False):
    """@brief Выполняет шаг поиска с приоритетом собственного сектора.

    @details Сначала выбирает достижимые необследованные клетки внутри сектора. Когда
    их не остаётся, продолжает поиск на остальной карте.

    @param drone Рассматриваемый дрон.
    @param world Модель среды.
    @param drones Список дронов.
    @param dt Шаг модельного времени в секундах.
    @param use_boids Учитывать правила стайного движения Boids.
    """
    mask = _sector_mask(drone)
    W = C.GRID_W

    def pick(order):
        """@brief Выбирает назначение и обновляет признак поиска в своём секторе.

        @param order Индексы клеток в порядке обхода.
        @return Индекс выбранной клетки или None.
        """
        # сначала ближайшая неисследованная клетка своего сектора,
        # если сектор исследован — ближайшая неисследованная вообще
        any_goal = None
        for i in order:
            cx, cy = i % W, i // W
            if drone.map[cy][cx]:
                continue
            if mask[cy][cx]:
                drone.in_zone = True
                return i
            if any_goal is None:
                any_goal = i
        drone.in_zone = False
        return any_goal

    tgt = _waypoint(drone, world, dt, pick)
    if drone.in_zone:
        if tgt is not None:
            _steer_to(drone, tgt[0], tgt[1], dt)
    else:
        if tgt is not None and use_boids:
            neigh = _neighbors_in_radius(drone, drones, world.params["comm_radius"], world)
            if neigh:
                # если цель слишком далеко от ближайшего соседа — корректируем
                nearest = min(neigh, key=lambda d: math.hypot(d.x - drone.x, d.y - drone.y))
                max_dist = world.params["comm_radius"] * 0.9
                dist_neigh_target = math.hypot(tgt[0] - nearest.x, tgt[1] - nearest.y)
                if dist_neigh_target > max_dist:
                    tgt = (drone.x + (tgt[0] - drone.x) * 0.4,
                           drone.y + (tgt[1] - drone.y) * 0.4)
        if tgt is None:
            _wander(drone, dt)
        else:
            _steer_to(drone, tgt[0], tgt[1], dt)
            # как в оригинале: вне своей зоны поворот выполняется дважды за кадр
            _steer_to(drone, tgt[0], tgt[1], dt)

    if use_boids:
        ax, ay = _boids_forces(drone, drones, world.params["comm_radius"], world)
        _apply_force_to_angle(drone, ax, ay, dt)
    _move(drone, world, drones, dt, bounce=(tgt is None))


STRATEGIES = {
    "random": random_walk,
    "stigmergy": stigmergy,
    "zones": zones,
}
