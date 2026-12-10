import math
import config as C


class Drone:
    _next_id = 0

    def __init__(self, x, y, rng, sector_angle=None, sector_span=None):
        self.id = Drone._next_id
        Drone._next_id += 1
        self.x = x
        self.y = y
        self.angle = rng.uniform(0, 2 * math.pi)
        self.rng = rng
        self.alive = True
        self.map = [[False] * C.GRID_W for _ in range(C.GRID_H)]
        # известные цели: dict(idx_target -> (x, y))
        self.known_targets = {}
        # зона (для zones): сектор-«треугольник» от центра карты
        self.sector_angle = sector_angle   # центральный угол, радианы
        self.sector_span = sector_span     # ширина сектора, радианы
        # текущая выбранная клетка (для stigmergy/зоны)
        self.target_cell = None

    def sense(self, world):
        """Заполняет личную карту и world.covered, помечает известные цели."""
        sr = world.params["sensor"]
        r_cells = int(math.ceil(sr / C.CELL_SIZE))
        cx0, cy0 = world.cell_of(self.x, self.y)
        for dy in range(-r_cells, r_cells + 1):
            for dx in range(-r_cells, r_cells + 1):
                cx, cy = cx0 + dx, cy0 + dy
                if 0 <= cx < C.GRID_W and 0 <= cy < C.GRID_H:
                    wx = (cx + 0.5) * C.CELL_SIZE
                    wy = (cy + 0.5) * C.CELL_SIZE
                    if math.hypot(wx - self.x, wy - self.y) <= sr:
                        self.map[cy][cx] = True
                        world.mark_covered(wx, wy)
        for i, t in enumerate(world.targets):
            if i in self.known_targets:
                continue
            if math.hypot(t["x"] - self.x, t["y"] - self.y) <= sr:
                self.known_targets[i] = (t["x"], t["y"])

    def merge_map(self, other_map):
        for cy in range(C.GRID_H):
            row = self.map[cy]
            orow = other_map[cy]
            for cx in range(C.GRID_W):
                if orow[cx]:
                    row[cx] = True

    def merge_targets(self, other_known):
        for k, v in other_known.items():
            if k not in self.known_targets:
                self.known_targets[k] = v