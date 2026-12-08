# drone.py
import math
import random
import config as C


class Drone:
    _next_id = 0

    def __init__(self, x, y, rng):
        self.id = Drone._next_id
        Drone._next_id += 1
        self.x = x
        self.y = y
        self.angle = rng.uniform(0, 2 * math.pi)
        self.rng = rng
        self.alive = True
        self.map = [[False] * C.GRID_W for _ in range(C.GRID_H)]

    def sense(self, world):
        # покрытие: все клетки в радиусе сенсора
        r_cells = int(math.ceil(C.SENSOR_RADIUS / C.CELL_SIZE))
        cx0, cy0 = world.cell_of(self.x, self.y)
        for dy in range(-r_cells, r_cells + 1):
            for dx in range(-r_cells, r_cells + 1):
                cx, cy = cx0 + dx, cy0 + dy
                if 0 <= cx < C.GRID_W and 0 <= cy < C.GRID_H:
                    wx = (cx + 0.5) * C.CELL_SIZE
                    wy = (cy + 0.5) * C.CELL_SIZE
                    if math.hypot(wx - self.x, wy - self.y) <= C.SENSOR_RADIUS:
                        self.map[cy][cx] = True
                        world.mark_covered(wx, wy)

    def merge_map(self, other_map):
        for cy in range(C.GRID_H):
            row = self.map[cy]
            orow = other_map[cy]
            for cx in range(C.GRID_W):
                if orow[cx]:
                    row[cx] = True

    def is_cell_known(self, cx, cy):
        return self.map[cy][cx]