import math
import random
import pygame
import config as C
from world import World
from drone import Drone
from strategies import STRATEGIES
from render import make_window, draw_world, draw_right_panel
from ui import LeftPanel


def _parse_seed(s):
    if s == "":
        return None
    try:
        return int(s)
    except ValueError:
        return None


def build_scene(applied_params, mountains=None, targets=None):
    Drone._next_id = 0
    seed_val = _parse_seed(applied_params["seed_targets"])
    world = World(seed=seed_val, params=dict(applied_params),
                  mountain_seed=_parse_seed(applied_params["seed_mountains"]))
    rng = random.Random(seed_val)
    n = applied_params["n_drones"]
    drones = []
    for i in range(n):
        sector_angle = (2 * math.pi * i / n) - math.pi / 2
        sector_span = 2 * math.pi / n
        drones.append(Drone(C.WORLD_W / 2, C.WORLD_H / 2,
                            random.Random(rng.random()),
                            sector_angle=sector_angle,
                            sector_span=sector_span))
    if mountains is None:
        world.generate_mountains(applied_params["mountain_pct"])
    else:
        world.set_mountains(mountains)
    if targets is None:
        world.spawn_targets(applied_params["n_targets"])
    else:
        world.targets = [{"x": x, "y": y, "found": False} for x, y in targets]
    return world, drones


def _scene_params(applied, seeds, keep_map=False, keep_targets=False):
    """Параметры сцены с конкретными сидами. Пустой сид заменяется случайным
    числом; оно запоминается в seeds, чтобы R мог восстановить ту же карту."""
    for key, keep in (("seed_mountains", keep_map), ("seed_targets", keep_targets)):
        if applied[key]:
            seeds[key] = applied[key]
        elif not (keep and key in seeds):
            seeds[key] = str(random.randrange(10**6))
    return {**applied, **seeds}


def _click_drone(pos, drones):
    ox, oy = C.LEFT_W, 0
    mx, my = pos
    for d in drones:
        if not d.alive:
            continue
        px = ox + int(d.x * C.WINDOW_SCALE)
        py = oy + int(d.y * C.WINDOW_SCALE)
        if math.hypot(mx - px, my - py) <= 12:
            return d
    return None


def _in_world_area(pos):
    ox, oy = C.LEFT_W, 0
    ww = int(C.WORLD_W * C.WINDOW_SCALE)
    wh = int(C.WORLD_H * C.WINDOW_SCALE)
    return ox <= pos[0] <= ox + ww and oy <= pos[1] <= oy + wh


def _cell_at(world, pos):
    return world.cell_of((pos[0] - C.LEFT_W) / C.WINDOW_SCALE,
                         pos[1] / C.WINDOW_SCALE)


def _snapshot(world):
    """Текущая карта и цели, чтобы пережить «Старт» и «Перезапуск»."""
    return set(world.mountain_cells), [(t["x"], t["y"]) for t in world.targets]


def main():
    screen, font, font_small = make_window()
    pygame.display.set_caption("Drone Swarm — test 3.0")
    clock = pygame.time.Clock()

    left = LeftPanel(screen, font, font_small, C.DEFAULTS)
    seeds = {}
    world, drones = build_scene(_scene_params(left.applied, seeds))
    paused = True
    comm_timer = 0.0
    running = True
    drone_view = None
    time_acc = 0.0
    custom_map = None   # клетки гор после ручной правки
    custom_targets = None
    paint = None        # при зажатой кнопке: True — ставить, False — стирать

    while running:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                running = False
                break
            if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
                running = False
                break
            stopped = paused or world.finished
            if e.type == pygame.MOUSEBUTTONUP and e.button == 1:
                paint = None
            # клик по миру — вид от дрона или редактор карты
            if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 \
                    and _in_world_area(e.pos) and stopped:
                d = None if world.finished else _click_drone(e.pos, drones)
                if d is not None or drone_view is not None:
                    drone_view = d
                else:
                    cx, cy = _cell_at(world, e.pos)
                    paint = (cx, cy) not in world.mountain_cells
                    if world.set_cell(cx, cy, paint, drones):
                        custom_map, custom_targets = _snapshot(world)
                continue
            # правая кнопка — поставить или убрать цель
            if e.type == pygame.MOUSEBUTTONDOWN and e.button == 3 \
                    and _in_world_area(e.pos) and stopped and drone_view is None:
                x = (e.pos[0] - C.LEFT_W) / C.WINDOW_SCALE
                y = e.pos[1] / C.WINDOW_SCALE
                if world.toggle_target(x, y, drones):
                    custom_map, custom_targets = _snapshot(world)
                continue
            if e.type == pygame.MOUSEMOTION and paint is not None:
                if stopped and e.buttons[0] and _in_world_area(e.pos):
                    if world.set_cell(*_cell_at(world, e.pos), paint, drones):
                        custom_map, custom_targets = _snapshot(world)
            # R — отменить правки и построить карту заново
            if e.type == pygame.KEYDOWN and e.scancode == pygame.KSCAN_R and stopped:
                custom_map = custom_targets = None
                world, drones = build_scene(
                    _scene_params(left.applied, seeds, True, True))
                paused, comm_timer, drone_view = True, 0.0, None
                continue
            action = left.handle_event(e, paused, world.finished)
            if action == "pause":
                if not world.finished:
                    paused = not paused
            elif action == "apply":
                if paused or world.finished:
                    old = left.applied
                    new_applied = left.apply()
                    # новые настройки гор заменяют ручные правки
                    if any(old[k] != new_applied[k]
                           for k in ("mountain_pct", "seed_mountains")):
                        custom_map = None
                    if any(old[k] != new_applied[k]
                           for k in ("n_targets", "seed_targets")):
                        custom_targets = None
                    world, drones = build_scene(
                        _scene_params(new_applied, seeds, custom_map is not None,
                                      custom_targets is not None),
                        custom_map, custom_targets)
                    paused = False
                    comm_timer = 0.0
                    drone_view = None
            elif action == "restart":
                left.restore_applied()
                world, drones = build_scene(
                    _scene_params(left.applied, seeds, custom_map is not None,
                                  custom_targets is not None),
                    custom_map, custom_targets)
                paused = False
                comm_timer = 0.0
                drone_view = None

        # сброс drone view, если дрон умер / завершено
        if drone_view is not None:
            if (not drone_view.alive) or world.finished:
                drone_view = None

        if not paused and not world.finished:
            p = left.applied
            # шаг DT не меняется: ускорение = больше шагов за кадр
            time_acc += left.time_scale
            while time_acc >= 1.0 and not world.finished:
                time_acc -= 1.0
                world.sim_time += C.DT
                if world.sim_time > p["quarantine"]:
                    for d in drones:
                        if d.alive and world.rng_fail.random() < p["p_fail"] * C.DT:
                            d.alive = False
                for d in drones:
                    if not d.alive:
                        continue
                    STRATEGIES[p["strategy"]](d, world, drones, C.DT,
                                              use_boids=p["use_boids"])
                    d.sense(world)
                comm_timer += C.DT
                if p["strategy"] == "zones" and comm_timer >= p["comm_interval"]:
                    comm_timer = 0.0
                    alive = [d for d in drones if d.alive]
                    for i in range(len(alive)):
                        for j in range(i + 1, len(alive)):
                            a, b = alive[i], alive[j]
                            # горы перекрывают связь
                            if math.hypot(a.x - b.x, a.y - b.y) <= p["comm_radius"] \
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

        screen.fill((220, 220, 220))
        left.draw(paused, world.finished)
        draw_world(screen, world, drones, left.applied, drone_view)
        # рамка клетки под мышью в редакторе
        mouse = pygame.mouse.get_pos()
        if (paused or world.finished) and drone_view is None and _in_world_area(mouse):
            cx, cy = _cell_at(world, mouse)
            side = int(C.CELL_SIZE * C.WINDOW_SCALE)
            pygame.draw.rect(screen, (255, 255, 255),
                             (C.LEFT_W + cx * side, cy * side, side, side), 2)
        draw_right_panel(screen, font, font_small, world, drones,
                         {**left.applied, "time_scale": left.time_scale},
                         paused, drone_view)
        if paused and not world.finished:
            surf = font.render("ПАУЗА (Space)", True, (200, 30, 30))
            screen.blit(surf, (C.LEFT_W + 10, 10))
        pygame.display.flip()
        clock.tick(C.FPS)

    pygame.quit()


if __name__ == "__main__":
    main()