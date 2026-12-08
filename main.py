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
    """Строит новую сцену по applied_params (то, с чем нужно запускать)."""
    Drone._next_id = 0
    seed_val = _parse_seed(applied_params["seed"])
    world = World(seed=seed_val, params=dict(applied_params))
    rng = random.Random(seed_val)
    drones = [Drone(C.WORLD_W / 2, C.WORLD_H / 2, random.Random(rng.random()))
              for _ in range(applied_params["n_drones"])]
    world.spawn_targets(applied_params["n_targets"])
    return world, drones


def main():
    screen, font, font_small = make_window()
    pygame.display.set_caption("Drone Swarm — alpha+++")
    clock = pygame.time.Clock()

    # старт: applied = дефолты, сразу пауза
    left = LeftPanel(screen, font, font_small, C.DEFAULTS)
    world, drones = build_scene(left.applied)
    paused = True
    comm_timer = 0.0
    running = True

    while running:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                running = False
                break
            if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
                running = False
                break
            action = left.handle_event(e, paused, world.finished)
            if action == "pause":
                if not world.finished:
                    paused = not paused
            elif action == "apply":
                    # «Старт»: применяем текущие поля и СРАЗУ запускаем новый прогон
                if paused or world.finished:
                    new_applied = left.apply()
                    world, drones = build_scene(new_applied)
                    paused = False
                    comm_timer = 0.0
            elif action == "restart":
                left.restore_applied()
                world, drones = build_scene(left.applied)
                paused = False
                comm_timer = 0.0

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
                STRATEGIES[p["strategy"]](d, world, drones, C.DT)
                d.sense(world)
            comm_timer += C.DT
            if p["strategy"] != "random" and comm_timer >= p["comm_interval"]:
                comm_timer = 0.0
                alive = [d for d in drones if d.alive]
                for i in range(len(alive)):
                    for j in range(i + 1, len(alive)):
                        a, b = alive[i], alive[j]
                        if math.hypot(a.x - b.x, a.y - b.y) <= p["comm_radius"]:
                            a.merge_map(b.map)
                            b.merge_map(a.map)
            world.check_targets(drones)
            if not world.any_alive(drones):
                world.finished = True
                world.finish_reason = "all_dead"

        screen.fill((220, 220, 220))
        left.draw(paused, world.finished)
        draw_world(screen, world, drones, left.applied)
        draw_right_panel(screen, font, font_small, world, drones,
                         left.applied, paused)
        if paused and not world.finished:
            surf = font.render("ПАУЗА (Space)", True, (200, 30, 30))
            screen.blit(surf, (C.LEFT_W + 10, 10))
        pygame.display.flip()
        clock.tick(C.FPS)

    pygame.quit()


if __name__ == "__main__":
    main()