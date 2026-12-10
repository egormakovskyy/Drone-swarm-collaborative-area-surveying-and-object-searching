import random
import math
import config as C


class World:
    def __init__(self, seed=None, params=None):
        self.params = params or dict(C.DEFAULTS)
        self.rng_scene = random.Random(seed)
        self.rng_fail = random.Random(seed)
        self.covered = [[False] * C.GRID_W for _ in range(C.GRID_H)]
        self.targets = []          # dict(x, y, found)
        self.sim_time = 0.0
        self.finished = False
        self.finish_reason = None

    def cell_of(self, x, y):
        cx = min(C.GRID_W - 1, max(0, int(x / C.CELL_SIZE)))
        cy = min(C.GRID_H - 1, max(0, int(y / C.CELL_SIZE)))
        return cx, cy

    def mark_covered(self, x, y):
        cx, cy = self.cell_of(x, y)
        self.covered[cy][cx] = True

    def spawn_targets(self, n):
        used = set()
        attempts = 0
        while len(self.targets) < n and attempts < 10000:
            attempts += 1
            x = self.rng_scene.uniform(5, C.WORLD_W - 5)
            y = self.rng_scene.uniform(5, C.WORLD_H - 5)
            c = self.cell_of(x, y)
            if c in used:
                continue
            used.add(c)
            self.targets.append({"x": x, "y": y, "found": False})

    def cell_covered_at_target(self, t):
        cx, cy = self.cell_of(t["x"], t["y"])
        return self.covered[cy][cx]

    def check_targets(self, drones):
        """Цель найдена, если расстояние до ближайшей точки её клетки <= sensor."""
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
                if math.hypot(nx - d.x, ny - d.y) <= sr:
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