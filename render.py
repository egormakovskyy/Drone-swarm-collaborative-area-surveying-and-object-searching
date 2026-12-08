import pygame
import math
import config as C

GREEN = (60, 160, 80)
ROSE = (235, 190, 200)
DRONE_ALIVE = (40, 40, 220)
DRONE_DEAD = (20, 20, 20)
TARGET = (240, 210, 40)
TARGET_FOUND = (200, 60, 200)
LINK = (40, 60, 120)
TEXT = (20, 20, 20)
PANEL_BG = (238, 238, 238)
BORDER = (120, 120, 120)
GRAY_OVERLAY = (140, 140, 140, 150)


def make_window():
    pygame.init()
    world_w = int(C.WORLD_W * C.WINDOW_SCALE)
    world_h = int(C.WORLD_H * C.WINDOW_SCALE)
    W = C.LEFT_W + world_w + C.RIGHT_W
    H = max(world_h, 720)
    screen = pygame.display.set_mode((W, H))
    font = pygame.font.SysFont("consolas", 16)
    font_small = pygame.font.SysFont("consolas", 13)
    return screen, font, font_small


def world_origin():
    return (C.LEFT_W, 0)


def draw_world(screen, world, drones, params):
    ox, oy = world_origin()
    ww = int(C.WORLD_W * C.WINDOW_SCALE)
    wh = int(C.WORLD_H * C.WINDOW_SCALE)
    pygame.draw.rect(screen, GREEN, (ox, oy, ww, wh))
    for cy in range(C.GRID_H):
        for cx in range(C.GRID_W):
            if world.covered[cy][cx]:
                px = ox + int(cx * C.CELL_SIZE * C.WINDOW_SCALE)
                py = oy + int(cy * C.CELL_SIZE * C.WINDOW_SCALE)
                pw = int(C.CELL_SIZE * C.WINDOW_SCALE) + 1
                ph = int(C.CELL_SIZE * C.WINDOW_SCALE) + 1
                pygame.draw.rect(screen, ROSE, (px, py, pw, ph))

    alive = [d for d in drones if d.alive]
    cr = params["comm_radius"]
    for i in range(len(alive)):
        for j in range(i + 1, len(alive)):
            a, b = alive[i], alive[j]
            if math.hypot(a.x - b.x, a.y - b.y) <= cr:
                pa = (ox + int(a.x * C.WINDOW_SCALE), oy + int(a.y * C.WINDOW_SCALE))
                pb = (ox + int(b.x * C.WINDOW_SCALE), oy + int(b.y * C.WINDOW_SCALE))
                pygame.draw.line(screen, LINK, pa, pb, 2)

    for t in world.targets:
        color = TARGET_FOUND if t["found"] else TARGET
        px = ox + int(t["x"] * C.WINDOW_SCALE)
        py = oy + int(t["y"] * C.WINDOW_SCALE)
        _star(screen, color, px, py, 6)

    for d in drones:
        if d.alive:
            continue
        px = ox + int(d.x * C.WINDOW_SCALE)
        py = oy + int(d.y * C.WINDOW_SCALE)
        pygame.draw.circle(screen, DRONE_DEAD, (px, py), 4)
    for d in drones:
        if not d.alive:
            continue
        px = ox + int(d.x * C.WINDOW_SCALE)
        py = oy + int(d.y * C.WINDOW_SCALE)
        pygame.draw.circle(screen, DRONE_ALIVE, (px, py), 6)
        ex = px + int(10 * math.cos(d.angle))
        ey = py + int(10 * math.sin(d.angle))
        pygame.draw.line(screen, DRONE_ALIVE, (px, py), (ex, ey), 2)

    pygame.draw.rect(screen, BORDER, (ox, oy, ww, wh), 2)

    # серый оверлей поверх поля мира, если симуляция завершена
    if world.finished:
        overlay = pygame.Surface((ww, wh), pygame.SRCALPHA)
        overlay.fill(GRAY_OVERLAY)
        screen.blit(overlay, (ox, oy))
        # текст поверх
        reason = {"targets": "Все цели найдены",
                  "all_dead": "Все дроны вышли из строя",
                  "manual": "Остановлено пользователем"}.get(world.finish_reason, "")
        if reason:
            font_big = pygame.font.SysFont("consolas", 22, bold=True)
            t1 = font_big.render("ЗАВЕРШЕНО", True, (60, 30, 30))
            screen.blit(t1, (ox + ww // 2 - t1.get_width() // 2, oy + wh // 2 - 40))
            t2 = font_big.render(reason, True, (60, 30, 30))
            screen.blit(t2, (ox + ww // 2 - t2.get_width() // 2, oy + wh // 2 + 0))
            t3 = pygame.font.SysFont("consolas", 16).render(
                "Перезапуск — начать заново", True, (60, 30, 30))
            screen.blit(t3, (ox + ww // 2 - t3.get_width() // 2, oy + wh // 2 + 36))


def draw_right_panel(screen, font, font_small, world, drones, params, paused):
    x0 = C.LEFT_W + int(C.WORLD_W * C.WINDOW_SCALE)
    W = C.RIGHT_W
    H = screen.get_height()
    pygame.draw.rect(screen, PANEL_BG, (x0, 0, W, H))
    pygame.draw.line(screen, BORDER, (x0, 0), (x0, H), 2)

    alive = sum(1 for d in drones if d.alive)
    found = sum(1 for t in world.targets if t["found"])
    total = len(world.targets)

    y = 14
    screen.blit(font.render("Статистика", True, TEXT), (x0 + 12, y)); y += 28
    for k, v in [("Стратегия", params["strategy"]),
                 ("Живых", f"{alive}/{len(drones)}"),
                 ("Время", f"{world.sim_time:7.2f} с"),
                 ("Целей найдено", f"{found}/{total}")]:
        screen.blit(font.render(f"{k}:", True, TEXT), (x0 + 12, y))
        screen.blit(font.render(str(v), True, TEXT), (x0 + 12, y + 18))
        y += 44

    if paused:
        screen.blit(font.render("ПАУЗА", True, (200, 30, 30)), (x0 + 12, y))

    y = H - 90
    pygame.draw.line(screen, BORDER, (x0 + 12, y - 6), (x0 + W - 12, y - 6), 1)
    screen.blit(font_small.render("Space — пауза", True, TEXT), (x0 + 12, y)); y += 18
    screen.blit(font_small.render("Esc — выход из программы", True, TEXT), (x0 + 12, y)); y += 18
    screen.blit(font_small.render("Применить — только на паузе", True, TEXT), (x0 + 12, y)); y += 18


def _star(screen, color, cx, cy, r):
    pts = []
    for k in range(10):
        ang = -math.pi / 2 + k * math.pi / 5
        rr = r if k % 2 == 0 else r * 0.45
        pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
    pygame.draw.polygon(screen, color, pts)