import random
import math
import config as C


class World:
    def __init__(self, seed=None, params=None):
        self.params = params or dict(C.DEFAULTS)
        self.rng_scene = random.Random(seed)          # позиции целей
        self.rng_fail = random.Random(seed)           # отказы (воспроизводимо по seed)
        self.covered = [[False] * C.GRID_W for _ in range(C.GRID_H)]
        self.targets = []
        self.sim_time = 0.0
        self.finished = False
        self.finish_reason = None                     # "targets" / "all_dead" / "manual"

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

    def check_targets(self, drones):
        if not self.targets:
            return
        sr = self.params["sensor"]
        for t in self.targets:
            if t["found"]:
                continue
            for d in drones:
                if not d.alive:
                    continue
                if math.hypot(d.x - t["x"], d.y - t["y"]) <= sr:
                    t["found"] = True
                    break
        if all(t["found"] for t in self.targets):
            self.finished = True
            self.finish_reason = "targets"

    def any_alive(self, drones):
        return any(d.alive for d in drones)