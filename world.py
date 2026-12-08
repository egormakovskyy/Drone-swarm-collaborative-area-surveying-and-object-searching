# world.py
import random
import math
import config as C


class World:
    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.covered = [[False] * C.GRID_W for _ in range(C.GRID_H)]
        self.targets = []           # список dict {"x","y","found"}
        self.sim_time = 0.0
        self.finished = False

    def cell_of(self, x, y):
        cx = min(C.GRID_W - 1, max(0, int(x / C.CELL_SIZE)))
        cy = min(C.GRID_H - 1, max(0, int(y / C.CELL_SIZE)))
        return cx, cy

    def mark_covered(self, x, y):
        cx, cy = self.cell_of(x, y)
        self.covered[cy][cx] = True

    def is_covered_cell(self, cx, cy):
        return self.covered[cy][cx]

    def spawn_targets(self, n):
        used_cells = set()
        attempts = 0
        while len(self.targets) < n and attempts < 10000:
            attempts += 1
            x = self.rng.uniform(5, C.WORLD_W - 5)
            y = self.rng.uniform(5, C.WORLD_H - 5)
            c = self.cell_of(x, y)
            if c in used_cells:
                continue
            used_cells.add(c)
            self.targets.append({"x": x, "y": y, "found": False})

    def check_targets(self, drones):
        for t in self.targets:
            if t["found"]:
                continue
            for d in drones:
                if not d.alive:
                    continue
                if math.hypot(d.x - t["x"], d.y - t["y"]) <= C.SENSOR_RADIUS:
                    t["found"] = True
                    break
        if self.targets and all(t["found"] for t in self.targets):
            self.finished = True

    def all_uncovered_cells(self):
        return [(cx, cy) for cy in range(C.GRID_H) for cx in range(C.GRID_W)
                if not self.covered[cy][cx]]