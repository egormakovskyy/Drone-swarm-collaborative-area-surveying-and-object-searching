# render.py
import pygame
import math
import config as C


GREEN = (60, 160, 80)
ROSE = (235, 190, 200)
DRONE = (40, 40, 220)
DEAD = (80, 80, 80)
TARGET = (240, 210, 40)
TARGET_FOUND = (200, 60, 200)
LINK = (180, 180, 180)
TEXT = (20, 20, 20)
PANEL_BG = (235, 235, 235)
BORDER = (120, 120, 120)


def make_window():
    pygame.init()
    W = int(C.WORLD_W * C.WINDOW_SCALE) + C.PANEL_W
    H = int(C.WORLD_H * C.WINDOW_SCALE)
    return pygame.display.set_mode((W, H)), pygame.font.SysFont("consolas", 16)


def draw(screen, font, world, drones, strategy_name):
    screen.fill(PANEL_BG)
    # поле
    world_px_w = int(C.WORLD_W * C.WINDOW_SCALE)
    world_px_h = int(C.WORLD_H * C.WINDOW_SCALE)
    pygame.draw.rect(screen, GREEN, (0, 0, world_px_w, world_px_h))
    # покрытие
    for cy in range(C.GRID_H):
        for cx in range(C.GRID_W):
            if world.covered[cy][cx]:
                px = int(cx * C.CELL_SIZE * C.WINDOW_SCALE)
                py = int(cy * C.CELL_SIZE * C.WINDOW_SCALE)
                pw = int(C.CELL_SIZE * C.WINDOW_SCALE) + 1
                ph = int(C.CELL_SIZE * C.WINDOW_SCALE) + 1
                pygame.draw.rect(screen, ROSE, (px, py, pw, ph))
    # связи
    alive = [d for d in drones if d.alive]
    for i in range(len(alive)):
        for j in range(i + 1, len(alive)):
            a, b = alive[i], alive[j]
            if math.hypot(a.x - b.x, a.y - b.y) <= C.COMM_RADIUS:
                pa = (int(a.x * C.WINDOW_SCALE), int(a.y * C.WINDOW_SCALE))
                pb = (int(b.x * C.WINDOW_SCALE), int(b.y * C.WINDOW_SCALE))
                pygame.draw.line(screen, LINK, pa, pb, 1)
    # цели
    for t in world.targets:
        color = TARGET_FOUND if t["found"] else TARGET
        px = int(t["x"] * C.WINDOW_SCALE)
        py = int(t["y"] * C.WINDOW_SCALE)
        _star(screen, color, px, py, 6)
    # дроны
    for d in drones:
        if not d.alive:
            continue
        px = int(d.x * C.WINDOW_SCALE)
        py = int(d.y * C.WINDOW_SCALE)
        pygame.draw.circle(screen, DRONE, (px, py), 6)
        ex = px + int(10 * math.cos(d.angle))
        ey = py + int(10 * math.sin(d.angle))
        pygame.draw.line(screen, DRONE, (px, py), (ex, ey), 2)

    # панель
    px0 = world_px_w
    pygame.draw.rect(screen, PANEL_BG, (px0, 0, C.PANEL_W, world_px_h))
    pygame.draw.line(screen, BORDER, (px0, 0), (px0, world_px_h), 2)
    lines = [
        f"Strategy: {strategy_name}",
        f"Alive: {len(alive)}/{len(drones)}",
        f"Time: {world.sim_time:6.2f} s",
        f"Targets: {sum(1 for t in world.targets if t['found'])}/{len(world.targets)}",
    ]
    if world.finished:
        lines.append("ALL TARGETS FOUND")
        lines.append("Press START to restart")
    y = 12
    for ln in lines:
        surf = font.render(ln, True, TEXT)
        screen.blit(surf, (px0 + 12, y))
        y += 22


def _star(screen, color, cx, cy, r):
    pts = []
    for k in range(10):
        ang = -math.pi / 2 + k * math.pi / 5
        rr = r if k % 2 == 0 else r * 0.45
        pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
    pygame.draw.polygon(screen, color, pts)