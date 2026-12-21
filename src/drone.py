"""@file
@brief Локальная память дрона и наблюдение за местностью.
"""

import math
import config as C
from world import ray_blocked


class Drone:
    """@brief Поисковый дрон с собственной картой, сенсором и планом движения."""
    _next_id = 0

    def __init__(self, x, y, rng, sector_angle=None, sector_span=None):
        """@brief Задаёт стартовую точку, случайный курс и сектор, создаёт пустые карты.

        @param x Координата X в единицах модели.
        @param y Координата Y в единицах модели.
        @param rng Генератор случайных чисел.
        @param sector_angle Направление центра сектора в радианах.
        @param sector_span Угловая ширина сектора в радианах.
        """
        self.id = Drone._next_id
        Drone._next_id += 1
        self.x = x
        self.y = y
        self.angle = rng.uniform(0, 2 * math.pi)
        self.rng = rng
        self.alive = True
        self.map = [[False] * C.GRID_W for _ in range(C.GRID_H)]
        # известные дрону горы (увиденные сенсором или полученные по связи)
        self.mtn = [[False] * C.GRID_W for _ in range(C.GRID_H)]
        self.mtn_cells = set()
        # растёт при каждом открытии новой горы — сигнал стратегиям перепланировать путь
        self.map_version = 0
        # известные цели: dict(idx_target -> (x, y))
        self.known_targets = {}
        # зона (для zones): сектор-«треугольник» от центра карты
        self.sector_angle = sector_angle   # центральный угол, радианы
        self.sector_span = sector_span     # ширина сектора, радианы
        self._sector_mask = None
        # текущая выбранная клетка (для stigmergy/зоны)
        self.target_cell = None
        # состояние планировщика пути (см. strategies.py)
        self.goal = None                   # индекс клетки-цели (cy * GRID_W + cx)
        self.path = []                     # список путевых точек (x, y)
        self.plan_version = -1
        self.replan_t = 1.0
        self.in_zone = True

    def visible_cells(self, world):
        """@brief Определяет клетки, видимые сенсору.

        @details Центр клетки должен лежать внутри круга обзора или на его границе.
        Первая гора на луче видна и закрывает клетки за ней.

        @param world Модель среды.
        @return Список пар индексов (cx, cy).
        """
        sr = world.params["sensor"]
        r_cells = int(math.ceil(sr / C.CELL_SIZE))
        cx0, cy0 = world.cell_of(self.x, self.y)
        check = world.has_mountains
        grid = world.mountains
        out = []
        for dy in range(-r_cells, r_cells + 1):
            for dx in range(-r_cells, r_cells + 1):
                cx, cy = cx0 + dx, cy0 + dy
                if 0 <= cx < C.GRID_W and 0 <= cy < C.GRID_H:
                    wx = (cx + 0.5) * C.CELL_SIZE
                    wy = (cy + 0.5) * C.CELL_SIZE
                    if math.hypot(wx - self.x, wy - self.y) <= sr:
                        if check and ray_blocked(grid, self.x, self.y, wx, wy,
                                                 ignore_end=True):
                            continue
                        out.append((cx, cy))
        return out

    def sense(self, world):
        """@brief Обновляет личную карту, общее покрытие и сведения о целях.

        @details Для записи координат цели проверяет расстояние до самого объекта и
        прямую видимость. Для покрытия учитывает центр клетки.

        @param world Модель среды.
        """
        for cx, cy in self.visible_cells(world):
            self.map[cy][cx] = True
            if world.mountains[cy][cx]:
                self._learn_mountain(cx, cy)
                world.seen_mountains.add((cx, cy))
            else:
                world.mark_covered((cx + 0.5) * C.CELL_SIZE, (cy + 0.5) * C.CELL_SIZE)
        sr = world.params["sensor"]
        for i, t in enumerate(world.targets):
            if i in self.known_targets:
                continue
            if math.hypot(t["x"] - self.x, t["y"] - self.y) <= sr and \
                    world.target_visible(self.x, self.y, t["x"], t["y"]):
                self.known_targets[i] = (t["x"], t["y"])

    def _learn_mountain(self, cx, cy):
        """@brief Запоминает новую гору и увеличивает версию карты для пересчёта маршрута.

        @param cx Индекс столбца.
        @param cy Индекс строки.
        """
        if not self.mtn[cy][cx]:
            self.mtn[cy][cx] = True
            self.mtn_cells.add((cx, cy))
            self.map_version += 1

    def merge_map(self, other_map):
        """@brief Добавляет обследованные соседом клетки к собственной карте.

        @param other_map Сетка обследованных соседом клеток.
        """
        for cy in range(C.GRID_H):
            row = self.map[cy]
            orow = other_map[cy]
            for cx in range(C.GRID_W):
                if orow[cx]:
                    row[cx] = True

    def merge_mountains(self, other_cells):
        """@brief Переносит новые горы на карту и при изменении повышает её версию.

        @param other_cells Горные клетки на карте соседа.
        """
        changed = False
        for cx, cy in other_cells:
            if not self.mtn[cy][cx]:
                self.mtn[cy][cx] = True
                self.mtn_cells.add((cx, cy))
                self.map[cy][cx] = True
                changed = True
        if changed:
            self.map_version += 1

    def merge_targets(self, other_known):
        """@brief Пополняет словарь известных целей, сохраняя уже записанные координаты.

        @param other_known Словарь координат целей соседа по индексам.
        """
        for k, v in other_known.items():
            if k not in self.known_targets:
                self.known_targets[k] = v
