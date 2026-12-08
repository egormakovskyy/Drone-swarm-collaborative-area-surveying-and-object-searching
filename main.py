# main.py — стартовое окно + цикл симуляции
import sys
import math
import random
import pygame
import config as C
from world import World
from drone import Drone
from strategies import STRATEGIES
from render import make_window, draw, TEXT, PANEL_BG, BORDER, DRONE


def start_menu(screen, font):
    """Модальное окно настроек. Возвращает dict или None (выход)."""
    strategies = ["random", "stigmergy", "zones", "boids"]
    strat_idx = 0
    n_drones = 5
    n_targets = 2
    seed_text = ""

    W, H = screen.get_size()
    clock = pygame.time.Clock()

    def field_rect(i):
        return pygame.Rect(W // 2 - 120, 120 + i * 60, 240, 36)

    while True:
        screen.fill(PANEL_BG)
        title = font.render("Drone Swarm — Setup", True, TEXT)
        screen.blit(title, (W // 2 - title.get_width() // 2, 30))

        for i, s in enumerate(strategies):
            r = pygame.Rect(W // 2 - 180, 90 + i * 40, 360, 32)
            pygame.draw.rect(screen, (200, 220, 200) if i == strat_idx else (240, 240, 240), r, border_radius=6)
            pygame.draw.rect(screen, BORDER, r, 2, border_radius=6)
            t = font.render(f"{i+1}. {s}", True, TEXT)
            screen.blit(t, (r.x + 10, r.y + 6))

        fr = field_rect(0)
        pygame.draw.rect(screen, (255, 255, 255), fr); pygame.draw.rect(screen, BORDER, fr, 1)
        t = font.render(f"Drones: {n_drones}", True, TEXT); screen.blit(t, (fr.x + 10, fr.y + 8))

        fr = field_rect(1)
        pygame.draw.rect(screen, (255, 255, 255), fr); pygame.draw.rect(screen, BORDER, fr, 1)
        t = font.render(f"Targets: {n_targets}", True, TEXT); screen.blit(t, (fr.x + 10, fr.y + 8))

        fr = field_rect(2)
        pygame.draw.rect(screen, (255, 255, 255), fr); pygame.draw.rect(screen, BORDER, fr, 1)
        t = font.render(f"Seed: {seed_text or '(random)'}", True, TEXT); screen.blit(t, (fr.x + 10, fr.y + 8))

        start_btn = pygame.Rect(W // 2 - 200, H - 90, 180, 44)
        quit_btn = pygame.Rect(W // 2 + 20, H - 90, 180, 44)
        pygame.draw.rect(screen, (120, 200, 120), start_btn, border_radius=8)
        pygame.draw.rect(screen, (200, 120, 120), quit_btn, border_radius=8)
        screen.blit(font.render("START", True, TEXT), (start_btn.x + 50, start_btn.y + 12))
        screen.blit(font.render("QUIT", True, TEXT), (quit_btn.x + 62, quit_btn.y + 12))

        pygame.display.flip()

        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                return None
            if e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4):
                    strat_idx = e.key - pygame.K_1
                elif e.key == pygame.K_LEFT:
                    n_drones = max(1, n_drones - 1)
                elif e.key == pygame.K_RIGHT:
                    n_drones = min(10, n_drones + 1)
                elif e.key == pygame.K_DOWN:
                    n_targets = max(1, n_targets - 1)
                elif e.key == pygame.K_UP:
                    n_targets = min(3, n_targets + 1)
                elif e.key == pygame.K_BACKSPACE:
                    seed_text = seed_text[:-1]
                elif e.key in range(pygame.K_0, pygame.K_9 + 1):
                    seed_text += chr(e.key)
                elif e.key == pygame.K_RETURN:
                    seed = int(seed_text) if seed_text else None
                    return {"strategy": strategies[strat_idx], "n_drones": n_drones,
                            "n_targets": n_targets, "seed": seed}
            if e.type == pygame.MOUSEBUTTONDOWN:
                if start_btn.collidepoint(e.pos):
                    seed = int(seed_text) if seed_text else None
                    return {"strategy": strategies[strat_idx], "n_drones": n_drones,
                            "n_targets": n_targets, "seed": seed}
                if quit_btn.collidepoint(e.pos):
                    return None
        clock.tick(C.FPS)


def build_world(params):
    Drone._next_id = 0
    world = World(seed=params["seed"])
    rng = random.Random(params["seed"])
    # все дроны из одной точки
    drones = [Drone(C.WORLD_W / 2, C.WORLD_H / 2, random.Random(rng.random()))
              for _ in range(params["n_drones"])]
    world._drones_ref = drones
    world.spawn_targets(params["n_targets"])
    return world, drones


def run_simulation(screen, font, params):
    world, drones = build_world(params)
    strategy_fn = STRATEGIES[params["strategy"]]
    paused = False
    clock = pygame.time.Clock()
    comm_timer = 0.0

    while True:
        dt = 0.0 if paused else C.DT

        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                return "quit"
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    return "menu"
                if e.key == pygame.K_SPACE:
                    paused = not paused
                if e.key == pygame.K_RETURN and world.finished:
                    return "restart"

        if not paused and not world.finished:
            world.sim_time += C.DT
            # отказы
            if world.sim_time > C.QUARANTINE_SEC:
                for d in drones:
                    if d.alive and random.random() < C.P_FAIL_PER_SEC * C.DT:
                        d.alive = False
            # движение + сенсор
            for d in drones:
                if not d.alive:
                    continue
                strategy_fn(d, world, drones, C.DT)
                d.sense(world)
            # обмен картами (кроме random)
            comm_timer += C.DT
            if params["strategy"] != "random" and comm_timer >= C.COMM_INTERVAL:
                comm_timer = 0.0
                alive = [d for d in drones if d.alive]
                for i in range(len(alive)):
                    for j in range(i + 1, len(alive)):
                        a, b = alive[i], alive[j]
                        if math.hypot(a.x - b.x, a.y - b.y) <= C.COMM_RADIUS:
                            a.merge_map(b.map)
                            b.merge_map(a.map)
            world.check_targets(drones)

        draw(screen, font, world, drones, params["strategy"])
        if paused:
            surf = font.render("PAUSED", True, (200, 30, 30))
            screen.blit(surf, (10, 10))
        pygame.display.flip()
        clock.tick(C.FPS)


def main():
    screen, font = make_window()
    pygame.display.set_caption("Drone Swarm Simulation")
    params = start_menu(screen, font)
    if params is None:
        pygame.quit()
        return
    while True:
        result = run_simulation(screen, font, params)
        if result == "quit":
            break
        if result == "menu":
            params = start_menu(screen, font)
            if params is None:
                break
        # "restart" — просто продолжаем цикл с теми же params
    pygame.quit()


if __name__ == "__main__":
    main()