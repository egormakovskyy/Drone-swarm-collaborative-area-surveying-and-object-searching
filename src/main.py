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


def build_scene(applied_params):
    Drone._next_id = 0
    seed_val = _parse_seed(applied_params["seed"])
    world = World(seed=seed_val, params=dict(applied_params))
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
    world.spawn_targets(applied_params["n_targets"])
    return world, drones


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


def main():
    screen, font, font_small = make_window()
    pygame.display.set_caption("Drone Swarm — test 3.0")
    clock = pygame.time.Clock()

    left = LeftPanel(screen, font, font_small, C.DEFAULTS)
    world, drones = build_scene(left.applied)
    paused = True
    comm_timer = 0.0
    running = True
    drone_view = None

    while running:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                running = False
                break
            if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
                running = False
                break
            # клик по миру — управление drone view
            if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and _in_world_area(e.pos):
                if paused and not world.finished:
                    if drone_view is None:
                        d = _click_drone(e.pos, drones)
                        if d is not None:
                            drone_view = d
                    else:
                        d = _click_drone(e.pos, drones)
                        if d is None:
                            drone_view = None
                        else:
                            drone_view = d
                    continue
            action = left.handle_event(e, paused, world.finished)
            if action == "pause":
                if not world.finished:
                    paused = not paused
            elif action == "apply":
                if paused or world.finished:
                    new_applied = left.apply()
                    world, drones = build_scene(new_applied)
                    paused = False
                    comm_timer = 0.0
                    drone_view = None
            elif action == "restart":
                left.restore_applied()
                world, drones = build_scene(left.applied)
                paused = False
                comm_timer = 0.0
                drone_view = None

        # сброс drone view, если дрон умер / завершено
        if drone_view is not None:
            if (not drone_view.alive) or world.finished:
                drone_view = None

        if not paused and not world.finished:
            p = left.applied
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
                        if math.hypot(a.x - b.x, a.y - b.y) <= p["comm_radius"]:
                            a.merge_map(b.map)
                            b.merge_map(a.map)
                            a.merge_targets(b.known_targets)
                            b.merge_targets(a.known_targets)
            world.check_targets(drones)
            if not world.any_alive(drones):
                world.finished = True
                world.finish_reason = "all_dead"

        screen.fill((220, 220, 220))
        left.draw(paused, world.finished)
        draw_world(screen, world, drones, left.applied, drone_view)
        draw_right_panel(screen, font, font_small, world, drones,
                         left.applied, paused, drone_view)
        if paused and not world.finished:
            surf = font.render("ПАУЗА (Space)", True, (200, 30, 30))
            screen.blit(surf, (C.LEFT_W + 10, 10))
        pygame.display.flip()
        clock.tick(C.FPS)

    pygame.quit()


if __name__ == "__main__":
    main()