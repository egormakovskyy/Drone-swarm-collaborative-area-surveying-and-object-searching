# strategies.py
import math
import random
import config as C


def _pick_target_cell(drone, cells):
    """Из списка клеток вернуть ближайшую к дрону (в мировых координатах)."""
    if not cells:
        return None
    best = None
    best_d = 1e18
    for cx, cy in cells:
        wx = (cx + 0.5) * C.CELL_SIZE
        wy = (cy + 0.5) * C.CELL_SIZE
        d = (wx - drone.x) ** 2 + (wy - drone.y) ** 2
        if d < best_d:
            best_d = d
            best = (wx, wy)
    return best


def random_walk(drone, world, drones, dt):
    if drone.rng.random() < 1.5 * dt:
        drone.angle += drone.rng.uniform(-math.pi / 2, math.pi / 2)
    _move(drone, world, dt)


def stigmergy(drone, world, drones, dt):
    # ищем ближайшую неисследованную (по личной карте) клетку
    unknown = [(cx, cy) for cy in range(C.GRID_H) for cx in range(C.GRID_W)
               if not drone.map[cy][cx]]
    tgt = _pick_target_cell(drone, unknown)
    if tgt is None:
        if drone.rng.random() < 2.0 * dt:
            drone.angle += drone.rng.uniform(-math.pi, math.pi)
    else:
        _steer_to(drone, tgt[0], tgt[1], dt)
    _move(drone, world, dt)


def zones(drone, world, drones, dt):
    # динамические зоны по Вороному: клетка принадлежит ближайшему живому дрону
    # дрон ищет ближайшую неисследованную клетку, для которой он — ближайший
    alive = [d for d in drones if d.alive]
    unknown = [(cx, cy) for cy in range(C.GRID_H) for cx in range(C.GRID_W)
               if not drone.map[cy][cx]]
    my_cells = []
    for cx, cy in unknown:
        wx = (cx + 0.5) * C.CELL_SIZE
        wy = (cy + 0.5) * C.CELL_SIZE
        best_d = 1e18
        best_dr = None
        for d in alive:
            dd = (d.x - wx) ** 2 + (d.y - wy) ** 2
            if dd < best_d:
                best_d = dd
                best_dr = d
        if best_dr is drone:
            my_cells.append((cx, cy))
    tgt = _pick_target_cell(drone, my_cells)
    if tgt is None:
        if drone.rng.random() < 2.0 * dt:
            drone.angle += drone.rng.uniform(-math.pi, math.pi)
    else:
        _steer_to(drone, tgt[0], tgt[1], dt)
    _move(drone, world, dt)


def boids(drone, world, drones, dt):
    # cohesion / alignment / separation + слабый инстинкт неисследованного
    ax = ay = 0.0
    cx = cy = 0.0
    vx = vy = 0.0
    n = 0
    sx = sy = 0.0
    for d in drones:
        if d is drone or not d.alive:
            continue
        dist = math.hypot(d.x - drone.x, d.y - drone.y)
        if dist > C.COMM_RADIUS:
            continue
        n += 1
        cx += d.x
        cy += d.y
        vx += math.cos(d.angle)
        vy += math.sin(d.angle)
        if dist < C.SLOW_RADIUS * 2:
            sx -= (d.x - drone.x)
            sy -= (d.y - drone.y)
    if n > 0:
        cx /= n; cy /= n
        vx /= n; vy /= n
        ax += (cx - drone.x) * 0.05
        ay += (cy - drone.y) * 0.05
        ax += vx * 0.3
        ay += vy * 0.3
        ax += sx * 0.8
        ay += sy * 0.8

    # инстинкт неисследованного
    unknown = [(cx_, cy_) for cy_ in range(C.GRID_H) for cx_ in range(C.GRID_W)
               if not drone.map[cy_][cx_]]
    tgt = _pick_target_cell(drone, unknown)
    if tgt is not None:
        ax += (tgt[0] - drone.x) * 0.004
        ay += (tgt[1] - drone.y) * 0.004

    # ограничим поворот
    desired = math.atan2(ay, ax) if (abs(ax) + abs(ay)) > 1e-9 else drone.angle
    diff = (desired - drone.angle + math.pi) % (2 * math.pi) - math.pi
    drone.angle += max(-2.5 * dt, min(2.5 * dt, diff))
    _move(drone, world, dt)


def _steer_to(drone, tx, ty, dt):
    desired = math.atan2(ty - drone.y, tx - drone.x)
    diff = (desired - drone.angle + math.pi) % (2 * math.pi) - math.pi
    drone.angle += max(-2.5 * dt, min(2.5 * dt, diff))


def _move(drone, world, dt):
    # замедление при близости к другому дрону
    speed = C.DRONE_SPEED
    for d in world._drones_ref:
        if d is drone or not d.alive:
            continue
        if math.hypot(d.x - drone.x, d.y - drone.y) < C.SLOW_RADIUS:
            speed *= C.SLOW_FACTOR
            break
    drone.x += math.cos(drone.angle) * speed * dt
    drone.y += math.sin(drone.angle) * speed * dt
    # отражение от границ
    if drone.x < 0: drone.x = 0; drone.angle = math.pi - drone.angle
    if drone.x > C.WORLD_W: drone.x = C.WORLD_W; drone.angle = math.pi - drone.angle
    if drone.y < 0: drone.y = 0; drone.angle = -drone.angle
    if drone.y > C.WORLD_H: drone.y = C.WORLD_H; drone.angle = -drone.angle


STRATEGIES = {
    "random": random_walk,
    "stigmergy": stigmergy,
    "zones": zones,
    "boids": boids,
}