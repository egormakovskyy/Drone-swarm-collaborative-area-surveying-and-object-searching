import math
import config as C


def _cell_center(cx, cy):
    return ((cx + 0.5) * C.CELL_SIZE, (cy + 0.5) * C.CELL_SIZE)


def _pick_nearest_uncovered(drone, world, use_merged=False):
    src = drone.map
    best = None
    best_d = 1e18
    for cy in range(C.GRID_H):
        row = src[cy]
        for cx in range(C.GRID_W):
            if not row[cx]:
                wx, wy = _cell_center(cx, cy)
                d = (wx - drone.x) ** 2 + (wy - drone.y) ** 2
                if d < best_d:
                    best_d = d
                    best = (wx, wy)
    return best


def _pick_zone_target(drone, world):
    best = None
    best_d = 1e18
    cx0, cy0 = C.GRID_W / 2, C.GRID_H / 2  # центр карты в клетках
    for cy in range(C.GRID_H):
        row = drone.map[cy]
        for cx in range(C.GRID_W):
            if row[cx]:
                continue
            # угол от центра карты к центру клетки
            wx, wy = _cell_center(cx, cy)
            ang = math.atan2(wy - C.WORLD_H / 2, wx - C.WORLD_W / 2)
            if not _angle_in_sector(ang, drone.sector_angle, drone.sector_span):
                continue
            d = (wx - drone.x) ** 2 + (wy - drone.y) ** 2
            if d < best_d:
                best_d = d
                best = (wx, wy)
    return best


def _angle_in_sector(ang, center, span):
    diff = (ang - center + math.pi) % (2 * math.pi) - math.pi
    return abs(diff) <= span / 2


def _sector_fully_explored(drone, world):
    for cy in range(C.GRID_H):
        for cx in range(C.GRID_W):
            if drone.map[cy][cx]:
                continue
            wx, wy = _cell_center(cx, cy)
            ang = math.atan2(wy - C.WORLD_H / 2, wx - C.WORLD_W / 2)
            if _angle_in_sector(ang, drone.sector_angle, drone.sector_span):
                return False
    return True


def _steer_to(drone, tx, ty, dt):
    desired = math.atan2(ty - drone.y, tx - drone.x)
    diff = (desired - drone.angle + math.pi) % (2 * math.pi) - math.pi
    drone.angle += max(-2.5 * dt, min(2.5 * dt, diff))


def _neighbors_in_radius(drone, drones, r):
    out = []
    for d in drones:
        if d is drone or not d.alive:
            continue
        if math.hypot(d.x - drone.x, d.y - drone.y) <= r:
            out.append(d)
    return out


def _boids_forces(drone, drones, r_comm):
    ax = ay = 0.0
    neigh = _neighbors_in_radius(drone, drones, r_comm)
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
    if abs(ax) + abs(ay) < 1e-9:
        return
    desired = math.atan2(ay, ax)
    diff = (desired - drone.angle + math.pi) % (2 * math.pi) - math.pi
    drone.angle += max(-2.5 * dt, min(2.5 * dt, diff))


def _move(drone, world, drones, dt):
    p = world.params
    speed = p["speed"]
    slow_r = max(3.0, speed * 0.3)
    for d in drones:
        if d is drone or not d.alive:
            continue
        if math.hypot(d.x - drone.x, d.y - drone.y) < slow_r:
            speed *= 0.5
            break
    drone.x += math.cos(drone.angle) * speed * dt
    drone.y += math.sin(drone.angle) * speed * dt
    if drone.x < 0: drone.x = 0; drone.angle = math.pi - drone.angle
    if drone.x > C.WORLD_W: drone.x = C.WORLD_W; drone.angle = math.pi - drone.angle
    if drone.y < 0: drone.y = 0; drone.angle = -drone.angle
    if drone.y > C.WORLD_H: drone.y = C.WORLD_H; drone.angle = -drone.angle


def random_walk(drone, world, drones, dt, use_boids=False):
    if drone.rng.random() < 1.5 * dt:
        drone.angle += drone.rng.uniform(-math.pi / 2, math.pi / 2)
    if use_boids:
        ax, ay = _boids_forces(drone, drones, world.params["comm_radius"])
        _apply_force_to_angle(drone, ax, ay, dt)
    _move(drone, world, drones, dt)


def stigmergy(drone, world, drones, dt, use_boids=False):
    sr = world.params["sensor"]
    neigh = _neighbors_in_radius(drone, drones, sr)
    taken = set()
    for d in neigh:
        if d.target_cell is not None:
            taken.add(d.target_cell)
    candidates = []
    for cy in range(C.GRID_H):
        for cx in range(C.GRID_W):
            if drone.map[cy][cx]:
                continue
            if (cx, cy) in taken:
                continue
            wx, wy = _cell_center(cx, cy)
            d2 = (wx - drone.x) ** 2 + (wy - drone.y) ** 2
            candidates.append((d2, cx, cy))
    candidates.sort()
    if candidates:
        _, cx, cy = candidates[0]
        drone.target_cell = (cx, cy)
        wx, wy = _cell_center(cx, cy)
        _steer_to(drone, wx, wy, dt)
    else:
        drone.target_cell = None
        if drone.rng.random() < 2.0 * dt:
            drone.angle += drone.rng.uniform(-math.pi, math.pi)

    # сепарация от соседей в радиусе сенсора
    ax = ay = 0.0
    for d in neigh:
        dist = math.hypot(d.x - drone.x, d.y - drone.y)
        if dist > 1e-6:
            ax -= (d.x - drone.x) / dist * 1.5
            ay -= (d.y - drone.y) / dist * 1.5
    if use_boids:
        bx, by = _boids_forces(drone, drones, world.params["comm_radius"])
        ax += bx; ay += by
    _apply_force_to_angle(drone, ax, ay, dt)
    _move(drone, world, drones, dt)


def zones(drone, world, drones, dt, use_boids=False):
    in_zone = not _sector_fully_explored(drone, world)
    if in_zone:
        tgt = _pick_zone_target(drone, world)
    else:
        tgt = _pick_nearest_uncovered(drone, world, use_merged=True)
        if tgt is not None and use_boids:
            neigh = _neighbors_in_radius(drone, drones, world.params["comm_radius"])
            if neigh:
                # если цель слишком далеко от ближайшего соседа — корректируем
                nearest = min(neigh, key=lambda d: math.hypot(d.x - drone.x, d.y - drone.y))
                max_dist = world.params["comm_radius"] * 0.9
                dist_to_target = math.hypot(tgt[0] - drone.x, tgt[1] - drone.y)
                dist_neigh_target = math.hypot(tgt[0] - nearest.x, tgt[1] - nearest.y)
                if dist_neigh_target > max_dist:
                    tgt = (drone.x + (tgt[0] - drone.x) * 0.4,
                           drone.y + (tgt[1] - drone.y) * 0.4)
        if tgt is None:
            if drone.rng.random() < 2.0 * dt:
                drone.angle += drone.rng.uniform(-math.pi, math.pi)
        else:
            _steer_to(drone, tgt[0], tgt[1], dt)
    if tgt is not None:
        _steer_to(drone, tgt[0], tgt[1], dt)

    if use_boids:
        ax, ay = _boids_forces(drone, drones, world.params["comm_radius"])
        _apply_force_to_angle(drone, ax, ay, dt)
    _move(drone, world, drones, dt)


STRATEGIES = {
    "random": random_walk,
    "stigmergy": stigmergy,
    "zones": zones,
}