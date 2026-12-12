import random
import math
import config as C

_DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def ray_blocked(grid, x0, y0, x1, y1, ignore_end=False):
    """Есть ли на отрезке (x0,y0)-(x1,y1) клетка-гора (grid[cy][cx] == True).

    Обход клеток по алгоритму Амануатидеса-Ву. Начальная клетка не проверяется
    (дрон всегда стоит в свободной клетке). Конечная клетка проверяется, если
    ignore_end=False; при ignore_end=True она игнорируется — так видна «передняя
    грань» горы, но не то, что за ней.
    """
    cs = C.CELL_SIZE
    cx = min(C.GRID_W - 1, max(0, int(x0 / cs)))
    cy = min(C.GRID_H - 1, max(0, int(y0 / cs)))
    ex = min(C.GRID_W - 1, max(0, int(x1 / cs)))
    ey = min(C.GRID_H - 1, max(0, int(y1 / cs)))
    n = abs(ex - cx) + abs(ey - cy)
    if n == 0:
        return False if ignore_end else grid[ey][ex]

    dx = x1 - x0
    dy = y1 - y0
    sx = 1 if dx > 0 else -1
    sy = 1 if dy > 0 else -1
    inf = float("inf")
    if dx != 0:
        t_dx = cs / abs(dx)
        t_max_x = ((cx + (1 if dx > 0 else 0)) * cs - x0) / dx
    else:
        t_dx = t_max_x = inf
    if dy != 0:
        t_dy = cs / abs(dy)
        t_max_y = ((cy + (1 if dy > 0 else 0)) * cs - y0) / dy
    else:
        t_dy = t_max_y = inf

    for step in range(n):
        # шагаем строго в сторону конечной клетки, поэтому ровно за n шагов придём в неё
        if cx == ex:
            cy += sy; t_max_y += t_dy
        elif cy == ey:
            cx += sx; t_max_x += t_dx
        elif t_max_x < t_max_y:
            cx += sx; t_max_x += t_dx
        else:
            cy += sy; t_max_y += t_dy
        if step == n - 1:
            return False if ignore_end else grid[cy][cx]
        if grid[cy][cx]:
            return True
    return False


class World:
    def __init__(self, seed=None, params=None, mountain_seed=None):
        self.params = params or dict(C.DEFAULTS)
        self.rng_scene = random.Random(seed)
        self.rng_fail = random.Random(seed)
        # у гор свой сид, независимый от сида целей
        self.rng_mountains = random.Random(None if mountain_seed is None
                                           else f"mountains-{mountain_seed}")
        self.seen_mountains = set()   # разведанные клетки гор
        self.covered = [[False] * C.GRID_W for _ in range(C.GRID_H)]
        self.mountains = [[False] * C.GRID_W for _ in range(C.GRID_H)]
        self.mountain_cells = set()     # те же горы в виде множества (для отрисовки)
        self.has_mountains = False
        self.targets = []          # dict(x, y, found)
        self.sim_time = 0.0
        self.finished = False
        self.finish_reason = None

    # ---------------- геометрия ----------------
    def cell_of(self, x, y):
        cx = min(C.GRID_W - 1, max(0, int(x / C.CELL_SIZE)))
        cy = min(C.GRID_H - 1, max(0, int(y / C.CELL_SIZE)))
        return cx, cy

    def mark_covered(self, x, y):
        cx, cy = self.cell_of(x, y)
        self.covered[cy][cx] = True

    # ---------------- горы ----------------
    def _near_start(self, cx, cy):
        wx, wy = (cx + 0.5) * C.CELL_SIZE, (cy + 0.5) * C.CELL_SIZE
        return math.hypot(wx - C.WORLD_W / 2, wy - C.WORLD_H / 2) <= C.MOUNTAIN_START_CLEAR

    def generate_mountains(self, pct):
        """Горы-«пятна», занимающие pct процентов клеток карты. Свободное
        пространство всегда остаётся связным."""
        rng = self.rng_mountains
        W, H = C.GRID_W, C.GRID_H
        goal = round(W * H * pct / 100)
        placed = 0
        fails = 0
        while placed < goal and fails < 100:
            cells = self._random_blob(rng) or []
            added = self._try_add(cells, goal - placed)
            placed += added
            fails = 0 if added else fails + 1
        # если крупные пятна больше не помещаются, добираем по одной клетке
        if placed < goal:
            rest = [(x, y) for y in range(H) for x in range(W)
                    if not self.mountains[y][x] and not self._near_start(x, y)]
            rng.shuffle(rest)
            for cell in rest:
                if placed >= goal:
                    break
                placed += self._try_add([cell], 1)
        self.mountain_cells = {(x, y) for y in range(H) for x in range(W)
                               if self.mountains[y][x]}
        self.has_mountains = bool(self.mountain_cells)

    def set_mountains(self, cells):
        """Готовая раскладка гор (из редактора карты)."""
        for x, y in cells:
            self.mountains[y][x] = True
        self.mountain_cells = set(cells)
        self.has_mountains = bool(cells)

    def set_cell(self, cx, cy, mountain, drones):
        """Ставит или убирает гору. False, если изменить клетку нельзя."""
        if self.mountains[cy][cx] == mountain:
            return False
        if mountain:
            start = self.cell_of(C.WORLD_W / 2, C.WORLD_H / 2)
            busy = {self.cell_of(d.x, d.y) for d in drones if d.alive}
            if (cx, cy) == start or (cx, cy) in busy:
                return False
            self.mountain_cells.add((cx, cy))
        else:
            self.mountain_cells.discard((cx, cy))
        self.mountains[cy][cx] = mountain
        self.has_mountains = bool(self.mountain_cells)
        # изменённая клетка снова считается неразведанной
        self.covered[cy][cx] = False
        self.seen_mountains.discard((cx, cy))
        for d in drones:
            d.map[cy][cx] = False
            d.mtn[cy][cx] = False
            d.mtn_cells.discard((cx, cy))
            d.map_version += 1
        return True

    def toggle_target(self, x, y, drones):
        """Убирает цель рядом с (x, y) или ставит новую. True, если что-то изменилось."""
        for i, t in enumerate(self.targets):
            if math.hypot(t["x"] - x, t["y"] - y) <= C.CELL_SIZE * 0.8:
                del self.targets[i]
                # номера целей после удалённой сдвигаются
                for d in drones:
                    d.known_targets = {k - (k > i): v
                                       for k, v in d.known_targets.items() if k != i}
                return True
        if not self._exposed(*self.cell_of(x, y)):
            return False          # в глубине горы цель не найти
        self.targets.append({"x": x, "y": y, "found": False})
        return True

    def _try_add(self, cells, limit):
        """Добавляет не более limit клеток; откатывает, если что-то отрезано."""
        grid = self.mountains
        new = [(x, y) for x, y in cells if not grid[y][x]][:limit]
        for x, y in new:
            grid[y][x] = True
        if new and not self._free_space_connected():
            for x, y in new:
                grid[y][x] = False
            return 0
        return len(new)

    def _random_blob(self, rng):
        W, H = C.GRID_W, C.GRID_H
        center = None
        for _try in range(100):
            cx, cy = rng.randrange(W), rng.randrange(H)
            if not self.mountains[cy][cx] and not self._near_start(cx, cy):
                center = (cx, cy)
                break
        if center is None:
            return None
        size = rng.randint(C.MOUNTAIN_MIN_CELLS, C.MOUNTAIN_MAX_CELLS)
        cells = [center]
        cellset = {center}
        tries = 0
        while len(cells) < size and tries < size * 30:
            tries += 1
            bx, by = rng.choice(cells)
            dx, dy = rng.choice(_DIRS)
            nx, ny = bx + dx, by + dy
            if not (0 <= nx < W and 0 <= ny < H):
                continue
            if (nx, ny) in cellset or self._near_start(nx, ny):
                continue
            cells.append((nx, ny))
            cellset.add((nx, ny))
        return cells

    def _free_space_connected(self):
        """Все свободные клетки достижимы от точки старта (4-связность)."""
        W, H = C.GRID_W, C.GRID_H
        grid = self.mountains
        total_free = sum(row.count(False) for row in grid)
        sx, sy = self.cell_of(C.WORLD_W / 2, C.WORLD_H / 2)
        seen = {(sx, sy)}
        stack = [(sx, sy)]
        while stack:
            cx, cy = stack.pop()
            for dx, dy in _DIRS:
                nx, ny = cx + dx, cy + dy
                if 0 <= nx < W and 0 <= ny < H and not grid[ny][nx] and (nx, ny) not in seen:
                    seen.add((nx, ny))
                    stack.append((nx, ny))
        return len(seen) == total_free

    def is_blocked(self, x, y):
        """Точка (x, y) находится внутри горы."""
        cx, cy = self.cell_of(x, y)
        return self.mountains[cy][cx]

    def los(self, ax, ay, bx, by):
        """Прямая видимость/связь между двумя точками (горы перекрывают)."""
        if not self.has_mountains:
            return True
        return not ray_blocked(self.mountains, ax, ay, bx, by)

    # ---------------- цели ----------------
    def _exposed(self, cx, cy):
        """Клетка свободна или горная клетка, граничащая со свободной
        (то есть её можно увидеть снаружи, а не только из глубины горы)."""
        if not self.mountains[cy][cx]:
            return True
        for dx, dy in _DIRS:
            nx, ny = cx + dx, cy + dy
            if 0 <= nx < C.GRID_W and 0 <= ny < C.GRID_H and not self.mountains[ny][nx]:
                return True
        return False

    def spawn_targets(self, n):
        used = set()
        attempts = 0
        while len(self.targets) < n and attempts < 10000:
            attempts += 1
            x = self.rng_scene.uniform(5, C.WORLD_W - 5)
            y = self.rng_scene.uniform(5, C.WORLD_H - 5)
            c = self.cell_of(x, y)
            if c in used or not self._exposed(*c):
                continue
            used.add(c)
            self.targets.append({"x": x, "y": y, "found": False})

    def target_visible(self, ax, ay, tx, ty):
        """Видимость цели из точки: цель может лежать на горе (видна её грань),
        но горы на пути к ней закрывают обзор."""
        if not self.has_mountains:
            return True
        return not ray_blocked(self.mountains, ax, ay, tx, ty, ignore_end=True)

    def cell_covered_at_target(self, t):
        cx, cy = self.cell_of(t["x"], t["y"])
        return self.covered[cy][cx]

    def check_targets(self, drones):
        """Цель найдена, если расстояние до ближайшей точки её клетки <= sensor
        и до цели есть прямая видимость (за горами цель не видна)."""
        sr = self.params["sensor"]
        for t in self.targets:
            if t["found"]:
                continue
            cx, cy = self.cell_of(t["x"], t["y"])
            # ближайшая точка клетки (cx, cy)
            x0 = cx * C.CELL_SIZE
            y0 = cy * C.CELL_SIZE
            x1 = x0 + C.CELL_SIZE
            y1 = y0 + C.CELL_SIZE
            for d in drones:
                if not d.alive:
                    continue
                nx = min(max(d.x, x0), x1)
                ny = min(max(d.y, y0), y1)
                if math.hypot(nx - d.x, ny - d.y) <= sr and \
                        self.target_visible(d.x, d.y, t["x"], t["y"]):
                    t["found"] = True
                    break
        if self.targets and all(t["found"] for t in self.targets):
            self.finished = True
            self.finish_reason = "targets"

    def any_alive(self, drones):
        return any(d.alive for d in drones)

    def target_in_cell(self, cx, cy):
        for i, t in enumerate(self.targets):
            tcx, tcy = self.cell_of(t["x"], t["y"])
            if tcx == cx and tcy == cy:
                return i
        return None
