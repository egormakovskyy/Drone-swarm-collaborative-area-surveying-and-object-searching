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
SECTOR_COLOR = (80, 180, 240)
MOUNTAIN_EDGE = (70, 70, 76)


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


def _sector_angle_of_cell(cx, cy):
    wx, wy = (cx + 0.5) * C.CELL_SIZE, (cy + 0.5) * C.CELL_SIZE
    return math.atan2(wy - C.WORLD_H / 2, wx - C.WORLD_W / 2)


def _angle_in_sector(ang, center, span):
    diff = (ang - center + math.pi) % (2 * math.pi) - math.pi
    return abs(diff) <= span / 2


def draw_world(screen, world, drones, params, drone_view=None):
    ox, oy = world_origin()
    ww = int(C.WORLD_W * C.WINDOW_SCALE)
    wh = int(C.WORLD_H * C.WINDOW_SCALE)
    pygame.draw.rect(screen, GREEN, (ox, oy, ww, wh))

    if drone_view is None:
        # всевидящий режим
        for cy in range(C.GRID_H):
            for cx in range(C.GRID_W):
                if world.covered[cy][cx]:
                    _fill_cell(screen, ox, oy, cx, cy, ROSE)
        _draw_mountains(screen, ox, oy, world.mountain_cells, world.seen_mountains)
        _draw_targets_all(screen, ox, oy, world)
        _draw_drone_links(screen, ox, oy, drones, params, world)
        _draw_drones(screen, ox, oy, drones)
    else:
        d = drone_view
        # карта выбранного дрона
        if params["strategy"] == "random":
            # у случайного блуждания нет памяти: видно только то, что в обзоре сейчас
            seen_mtn = set()
            for cx, cy in d.visible_cells(world):
                if world.mountains[cy][cx]:
                    seen_mtn.add((cx, cy))
                else:
                    _fill_cell(screen, ox, oy, cx, cy, ROSE)
            _draw_mountains(screen, ox, oy, seen_mtn, seen_mtn)
        else:
            for cy in range(C.GRID_H):
                for cx in range(C.GRID_W):
                    if d.map[cy][cx] and not d.mtn[cy][cx]:
                        _fill_cell(screen, ox, oy, cx, cy, ROSE)
            _draw_mountains(screen, ox, oy, d.mtn_cells, d.mtn_cells)
        # сектор зоны (исходный) — голубой пунктир
        if params["strategy"] == "zones" and d.sector_span is not None:
            _draw_sector(screen, ox, oy, d)
        # цели: только известные дрону
        for idx, (tx, ty) in d.known_targets.items():
            t = world.targets[idx]
            color = TARGET_FOUND if t["found"] else TARGET
            px = ox + int(tx * C.WINDOW_SCALE)
            py = oy + int(ty * C.WINDOW_SCALE)
            _star(screen, color, px, py, 6)
        # дроны: видны в радиусе связи
        cr = params["comm_radius"]
        visible = [x for x in drones if x.alive and
                   (x is d or (math.hypot(x.x - d.x, x.y - d.y) <= cr
                               and world.los(d.x, d.y, x.x, x.y)))]
        # линии связи: транзитивная сеть среди видимых (только zones)
        if params["strategy"] == "zones":
            for i in range(len(visible)):
                for j in range(i + 1, len(visible)):
                    a, b = visible[i], visible[j]
                    if math.hypot(a.x - b.x, a.y - b.y) <= cr and world.los(a.x, a.y, b.x, b.y):
                        pa = (ox + int(a.x * C.WINDOW_SCALE), oy + int(a.y * C.WINDOW_SCALE))
                        pb = (ox + int(b.x * C.WINDOW_SCALE), oy + int(b.y * C.WINDOW_SCALE))
                        pygame.draw.line(screen, LINK, pa, pb, 2)
        # сам дрон и другие
        for x in visible:
            px = ox + int(x.x * C.WINDOW_SCALE)
            py = oy + int(x.y * C.WINDOW_SCALE)
            color = DRONE_ALIVE if x is d else (100, 100, 200)
            pygame.draw.circle(screen, color, (px, py), 6)
            ex = px + int(10 * math.cos(x.angle))
            ey = py + int(10 * math.sin(x.angle))
            pygame.draw.line(screen, color, (px, py), (ex, ey), 2)

    pygame.draw.rect(screen, BORDER, (ox, oy, ww, wh), 2)

    if world.finished:
        overlay = pygame.Surface((ww, wh), pygame.SRCALPHA)
        overlay.fill(GRAY_OVERLAY)
        screen.blit(overlay, (ox, oy))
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


def _fill_cell(screen, ox, oy, cx, cy, color):
    px = ox + int(cx * C.CELL_SIZE * C.WINDOW_SCALE)
    py = oy + int(cy * C.CELL_SIZE * C.WINDOW_SCALE)
    pw = int(C.CELL_SIZE * C.WINDOW_SCALE) + 1
    ph = int(C.CELL_SIZE * C.WINDOW_SCALE) + 1
    pygame.draw.rect(screen, color, (px, py, pw, ph))


def _draw_targets_all(screen, ox, oy, world):
    for t in world.targets:
        color = TARGET_FOUND if t["found"] else TARGET
        px = ox + int(t["x"] * C.WINDOW_SCALE)
        py = oy + int(t["y"] * C.WINDOW_SCALE)
        _star(screen, color, px, py, 6)


def _draw_mountains(screen, ox, oy, cells, explored):
    """Горы: неразведанные клетки серые, разведанные — коричневые."""
    ps = int(C.CELL_SIZE * C.WINDOW_SCALE)
    for cx, cy in cells:
        px = ox + cx * ps
        py = oy + cy * ps
        shade = 108 + ((cx * 31 + cy * 17) % 4) * 6
        color = ((shade + 70, shade + 25, shade - 10) if (cx, cy) in explored
                 else (shade, shade, shade + 4))
        pygame.draw.rect(screen, color, (px, py, ps + 1, ps + 1))
    # тёмный контур по внешней границе гор
    for cx, cy in cells:
        px = ox + cx * ps
        py = oy + cy * ps
        if (cx, cy - 1) not in cells:
            pygame.draw.line(screen, MOUNTAIN_EDGE, (px, py), (px + ps, py), 2)
        if (cx, cy + 1) not in cells:
            pygame.draw.line(screen, MOUNTAIN_EDGE, (px, py + ps), (px + ps, py + ps), 2)
        if (cx - 1, cy) not in cells:
            pygame.draw.line(screen, MOUNTAIN_EDGE, (px, py), (px, py + ps), 2)
        if (cx + 1, cy) not in cells:
            pygame.draw.line(screen, MOUNTAIN_EDGE, (px + ps, py), (px + ps, py + ps), 2)


def _draw_drone_links(screen, ox, oy, drones, params, world):
    # линии только для zones
    if params["strategy"] != "zones":
        return
    alive = [d for d in drones if d.alive]
    cr = params["comm_radius"]
    for i in range(len(alive)):
        for j in range(i + 1, len(alive)):
            a, b = alive[i], alive[j]
            if math.hypot(a.x - b.x, a.y - b.y) <= cr and world.los(a.x, a.y, b.x, b.y):
                pa = (ox + int(a.x * C.WINDOW_SCALE), oy + int(a.y * C.WINDOW_SCALE))
                pb = (ox + int(b.x * C.WINDOW_SCALE), oy + int(b.y * C.WINDOW_SCALE))
                pygame.draw.line(screen, LINK, pa, pb, 2)


def _draw_drones(screen, ox, oy, drones):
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


def _draw_sector(screen, ox, oy, d):
    cx = ox + int(C.WORLD_W / 2 * C.WINDOW_SCALE)
    cy = oy + int(C.WORLD_H / 2 * C.WINDOW_SCALE)
    r = max(C.WORLD_W, C.WORLD_H) * C.WINDOW_SCALE
    a1 = d.sector_angle - d.sector_span / 2
    a2 = d.sector_angle + d.sector_span / 2
    # две границы сектора — пунктиром
    for ang in (a1, a2):
        _dashed_line(screen, (cx, cy),
                     (cx + int(r * math.cos(ang)), cy + int(r * math.sin(ang))),
                     SECTOR_COLOR)


def _dashed_line(screen, p1, p2, color, dash=8, gap=6):
    x1, y1 = p1; x2, y2 = p2
    length = math.hypot(x2 - x1, y2 - y1)
    if length < 1:
        return
    ux, uy = (x2 - x1) / length, (y2 - y1) / length
    t = 0.0
    while t < length:
        xa = x1 + ux * t
        ya = y1 + uy * t
        xb = x1 + ux * min(t + dash, length)
        yb = y1 + uy * min(t + dash, length)
        pygame.draw.line(screen, color, (xa, ya), (xb, yb), 2)
        t += dash + gap


def draw_right_panel(screen, font, font_small, world, drones, params, paused, drone_view=None):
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
                 ("Boids", "да" if params["use_boids"] else "нет"),
                 ("Горы", f"{100 * len(world.mountain_cells) / (C.GRID_W * C.GRID_H):.0f}% карты"),
                 ("Живых", f"{alive}/{len(drones)}"),
                 ("Время", f"{world.sim_time:7.2f} с"),
                 ("Целей найдено", f"{found}/{total}"),
                 ("Скорость времени", f"x{params.get('time_scale', 1)}")]:
        screen.blit(font.render(f"{k}:", True, TEXT), (x0 + 12, y))
        screen.blit(font.render(str(v), True, TEXT), (x0 + 12, y + 18))
        y += 44

    if paused:
        screen.blit(font.render("ПАУЗА", True, (200, 30, 30)), (x0 + 12, y)); y += 26
    if drone_view is not None:
        screen.blit(font_small.render(f"Вид от дрона #{drone_view.id}",
                                      True, (60, 60, 160)), (x0 + 12, y)); y += 22

    y = H - 180
    pygame.draw.line(screen, BORDER, (x0 + 12, y - 6), (x0 + W - 12, y - 6), 1)
    for hint in ("− и + — скорость времени", "Мышь на поле + клавиши",
                 "ЛКМ по клетке — гора", "ПКМ по карте — цель", "R — сбросить правки"):
        screen.blit(font_small.render(hint, True, TEXT), (x0 + 12, y)); y += 18
    screen.blit(font_small.render("Space — пауза", True, TEXT), (x0 + 12, y)); y += 18
    screen.blit(font_small.render("Esc — выход из программы", True, TEXT), (x0 + 12, y)); y += 18
    screen.blit(font_small.render("ЛКМ по дрону — вид от дрона", True, TEXT), (x0 + 12, y)); y += 18


def _star(screen, color, cx, cy, r):
    pts = []
    for k in range(10):
        ang = -math.pi / 2 + k * math.pi / 5
        rr = r if k % 2 == 0 else r * 0.45
        pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
    pygame.draw.polygon(screen, color, pts)