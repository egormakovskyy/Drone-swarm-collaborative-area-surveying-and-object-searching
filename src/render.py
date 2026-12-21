"""@file
@brief Геометрия окна и отрисовка карты в Pygame.
"""

import math
from collections import deque
from functools import lru_cache
from pathlib import Path

import pygame

import config as C

CANVAS = (12, 24, 28)
PANEL = (19, 34, 39)
FIELD = (26, 45, 51)
BORDER = (42, 62, 68)
TEXT = (235, 245, 242)
MUTED = (158, 181, 182)
ACCENT = (105, 225, 190)
AMBER = (255, 195, 107)
DANGER = (244, 133, 127)

MIN_SIZE = (1184, 720)


class Layout:
    """@brief Размещение панелей и преобразование координат карты."""
    def __init__(self, size):
        """@brief Вычисляет размеры и положение карты и панелей.

        @param size Размер области в пикселях.
        """
        width, height = size
        self.size = size
        self.help = pygame.Rect(16, height - 56, width - 32, 46)
        panel_height = self.help.top - 94
        left_width, right_width, gap = 244, 294, 16
        available = width - left_width - right_width - 4 * gap
        scale = min(available / C.WORLD_W, panel_height / C.WORLD_H)
        map_width, map_height = (
            round(C.WORLD_W * scale),
            round(C.WORLD_H * scale),
        )
        start = (width - left_width - right_width - map_width - 2 * gap) // 2
        self.left = pygame.Rect(start, 82, left_width, panel_height)
        map_top = self.left.y + (panel_height - map_height) // 2
        self.map = pygame.Rect(
            self.left.right + gap, map_top, map_width, map_height
        )
        self.right = pygame.Rect(
            self.map.right + gap, 82, right_width, panel_height
        )

    def world_to_map(self, x, y):
        """@brief Переводит модельные координаты в пиксели относительно начала карты.

        @param x Координата X в единицах модели.
        @param y Координата Y в единицах модели.
        @return Пара целых координат на карте.
        """
        return (
            round(x * self.map.width / C.WORLD_W),
            round(y * self.map.height / C.WORLD_H),
        )

    def screen_to_world(self, pos):
        """@brief Переводит позицию в окне в координаты модели.

        @param pos Позиция в пикселях.
        @return Пара координат в условных единицах.
        """
        return (
            (pos[0] - self.map.x) * C.WORLD_W / self.map.width,
            (pos[1] - self.map.y) * C.WORLD_H / self.map.height,
        )

    def cell_rect(self, cx, cy):
        """@brief Определяет границы клетки на карте.

        @param cx Индекс столбца.
        @param cy Индекс строки.
        @return Прямоугольник Pygame в пикселях.
        """
        x, y = self.world_to_map(cx * C.CELL_SIZE, cy * C.CELL_SIZE)
        end_x, end_y = self.world_to_map(
            (cx + 1) * C.CELL_SIZE, (cy + 1) * C.CELL_SIZE
        )
        return pygame.Rect(x, y, end_x - x, end_y - y)

    def drone_at(self, pos, drones, selected=None, *, include_failed=False):
        """@brief Ищет дрон рядом с указателем.

        @param pos Позиция в пикселях.
        @param drones Список дронов.
        @param selected Выбранный дрон или None.
        @param include_failed Учитывать выбывшие аппараты.
        @return Дрон в пределах 16 пикселей или None.
        """
        x, y = pos[0] - self.map.x, pos[1] - self.map.y
        nearby = []
        for drone in drones:
            if drone.alive or include_failed:
                dx, dy = self.world_to_map(drone.x, drone.y)
                nearby.append((math.hypot(dx - x, dy - y), drone))
        distance, drone = min(
            nearby,
            key=lambda item: (
                item[0], item[1] is not selected, not item[1].alive, -item[1].id
            ),
            default=(math.inf, None),
        )
        return drone if distance <= 16 else None


class Fonts:
    """@brief Набор шрифтов для заголовков, подписей и показателей."""
    def __init__(self):
        """@brief Подготавливает шрифты разных размеров."""
        family = "segoeui,dejavusans,arial"
        self.small = pygame.font.SysFont(family, 12)
        self.body = pygame.font.SysFont(family, 14)
        self.heading = pygame.font.SysFont(family, 17, bold=True)
        self.title = pygame.font.SysFont(family, 23, bold=True)
        self.metric = pygame.font.SysFont(family, 34, bold=True)
        self.mono = pygame.font.SysFont("consolas,dejavusansmono", 12)


class Window:
    """@brief Окно симулятора с масштабированием для небольших экранов."""

    def __init__(self):
        """@brief Создаёт окно и настраивает начальную область вывода."""
        pygame.init()
        width, height = pygame.display.get_desktop_sizes()[0]
        self.windowed_size = (
            min(1440, max(640, width - 64)),
            min(900, max(480, height - 100)),
        )
        if pygame.display.get_driver() == "dummy":
            self.windowed_size = MIN_SIZE
        self.fullscreen = False
        pygame.display.set_mode(self.windowed_size, pygame.RESIZABLE)
        pygame.display.set_caption("Поиск в горах · Симулятор роя")
        self.layout = None
        self.display = None
        self.display_size = None
        self.refresh()

    def refresh(self):
        """@brief Согласует область отрисовки с размером окна.

        @return Признак изменения компоновки.
        """
        display = pygame.display.get_surface()
        width, height = display.get_size()
        canvas_size = (max(width, MIN_SIZE[0]), max(height, MIN_SIZE[1]))
        size_changed = self.layout is None or self.layout.size != canvas_size
        if size_changed:
            self.layout = Layout(canvas_size)
        changed = (
            self.display_size != (width, height) or self.display is not display
        )
        if changed:
            self.display = display
            self.display_size = (width, height)
            if (width, height) == canvas_size:
                self.canvas = display
                self.output = display.get_rect()
            else:
                self.canvas = pygame.Surface(canvas_size).convert()
                self.output = self.canvas.get_rect().fit(display.get_rect())
                self.output.size = (
                    max(1, self.output.width),
                    max(1, self.output.height),
                )
        return changed

    def toggle_fullscreen(self):
        """@brief Переключает оконный и полноэкранный режимы."""
        if not self.fullscreen:
            self.windowed_size = self.display.get_size()
            pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        else:
            pygame.display.set_mode(self.windowed_size, pygame.RESIZABLE)
        self.fullscreen = not self.fullscreen
        self.refresh()

    def position(self, pointer):
        """@brief Учитывает масштаб и смещение области вывода при обработке мыши.

        @param pointer Координаты мыши в окне.
        @return Позиция указателя на рабочей поверхности интерфейса.
        """
        x, y = pointer
        return (
            (x - self.output.x) * self.layout.size[0] // self.output.width,
            (y - self.output.y) * self.layout.size[1] // self.output.height,
        )

    def present(self):
        """@brief Выводит готовый кадр на экран с учётом масштаба."""
        if self.canvas is not self.display:
            self.display.fill(CANVAS)
            self.display.blit(
                pygame.transform.smoothscale(self.canvas, self.output.size),
                self.output,
            )
        pygame.display.flip()


@lru_cache(maxsize=1024)
def _text_image(font, value, color):
    """@brief Создаёт и кэширует изображение надписи.

    @param font Шрифт надписи.
    @param value Отображаемое значение.
    @param color Цвет текста.
    @return Поверхность Pygame с текстом.
    """
    return font.render(value, True, color)


def label(surface, font, value, pos, color=TEXT, anchor="topleft"):
    """@brief Размещает надпись по заданной точке привязки.

    @param surface Поверхность для рисования.
    @param font Шрифт надписи.
    @param value Отображаемое значение.
    @param pos Позиция в пикселях.
    @param color Цвет текста.
    @param anchor Точка привязки прямоугольника текста.
    """
    image = _text_image(font, str(value), color)
    surface.blit(image, image.get_rect(**{anchor: pos}))


def panel(surface, rect, fill=PANEL, radius=12):
    """@brief Рисует панель со скруглёнными углами.

    @param surface Поверхность для рисования.
    @param rect Границы элемента в пикселях.
    @param fill Цвет заливки.
    @param radius Радиус скругления в пикселях.
    """
    pygame.draw.rect(surface, fill, rect, border_radius=radius)
    pygame.draw.rect(surface, BORDER, rect, width=1, border_radius=radius)


def clock_text(seconds):
    """@brief Форматирует время миссии.

    @param seconds Модельное время в секундах.
    @return Строка минут и секунд в формате ММ:СС.
    """
    minutes, seconds = divmod(int(seconds + 1e-7), 60)
    return f"{minutes:02}:{seconds:02}"


def drone_name(drone):
    """@brief Формирует обозначение дрона для интерфейса.

    @param drone Рассматриваемый дрон.
    @return Номер с префиксом D- и нумерацией от единицы.
    """
    return f"D-{drone.id + 1:02}"


def map_counts(world):
    """@brief Подсчитывает покрытие свободной территории.

    @param world Модель среды.
    @return Число обследованных и общее число свободных клеток.
    """
    covered = sum(sum(row) for row in world.covered)
    free = C.GRID_W * C.GRID_H - len(world.mountain_cells)
    return covered, free


def connected(a, b, world, radius):
    """@brief Проверяет расстояние и прямую видимость между аппаратами.

    @param a Первый аппарат.
    @param b Второй аппарат.
    @param world Модель среды.
    @param radius Радиус связи в единицах модели.
    @return True, если пара находится в зоне связи.
    """
    return math.hypot(a.x - b.x, a.y - b.y) <= radius and world.los(
        a.x, a.y, b.x, b.y
    )


def visible_drones(drones, view, world, radius):
    """@brief Определяет доступные для отображения и выбора аппараты.

    @param drones Список дронов.
    @param view Дрон для локального просмотра или None для общей карты.
    @param world Модель среды.
    @param radius Радиус связи в единицах модели.
    @return Весь рой на общей карте или наблюдатель и доступные ему активные соседи.
    """
    if view is None:
        return drones
    return [
        d for d in drones
        if d.alive and (d is view or connected(d, view, world, radius))
    ]


def _adjacent(cx, cy):
    """@brief Перечисляет соседей клетки по сторонам.

    @param cx Индекс столбца.
    @param cy Индекс строки.
    @return Четыре пары индексов без проверки границ карты.
    """
    return ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1))


class Terrain:
    """@brief Кэш изображений рельефа для заданного расположения гор."""

    def __init__(self):
        """@brief Подготавливает текстуры и кэш местности."""
        path = Path(__file__).with_name("assets") / "terrain.jpg"
        atlas = pygame.image.load(path).convert()
        half = atlas.get_width() // 2
        height = atlas.get_height()
        self.grass_texture = atlas.subsurface((0, 0, half, height))
        self.rock_texture = atlas.subsurface((half, 0, half, height))

    def resize(self, size):
        """@brief Адаптирует изображение рельефа к размеру карты.

        @param size Размер области в пикселях.
        """
        self.size = size
        self.grass = pygame.transform.smoothscale(self.grass_texture, size)
        self.rock = pygame.transform.smoothscale(self.rock_texture, size)
        self.grass.fill((224, 233, 211), special_flags=pygame.BLEND_RGB_MULT)
        self._key = None
        self._cached = None

    def draw(self, cells, seed):
        """@brief Формирует фон карты или использует сохранённое изображение.

        @param cells Набор горных клеток.
        @param seed Начальное значение генератора.
        @return Поверхность с рельефом.
        """
        key = (frozenset(cells), seed)
        if key == self._key:
            return self._cached

        shift = sum(map(ord, str(seed or "")))
        terrain = pygame.transform.flip(
            self.grass, bool(shift % 2), bool(shift % 3)
        )
        if cells:
            mask = pygame.Surface((C.GRID_W, C.GRID_H), pygame.SRCALPHA)
            mask.fill((255, 255, 255, 0))
            for cell in cells:
                mask.set_at(cell, (255, 255, 255, 255))
            # Blend the slopes while keeping obstacles on the grid.
            slopes = pygame.transform.smoothscale(mask, self.size)
            rock = self._shaded_rock(cells).convert_alpha()
            rock.blit(slopes, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            terrain.blit(rock, (0, 0))

        self._key, self._cached = key, terrain
        return terrain

    def _shaded_rock(self, cells):
        """@brief Накладывает затенение на горные участки.

        @param cells Набор горных клеток.
        @return Изображение скал с учётом соседних клеток.
        """
        # Give connected mountains a ridge based on their outer edge.
        depth = {
            cell: 1
            for cell in cells
            if any(neighbor not in cells for neighbor in _adjacent(*cell))
        }
        queue = deque(depth)
        while queue:
            cell = queue.popleft()
            for neighbor in _adjacent(*cell):
                if neighbor in cells and neighbor not in depth:
                    depth[neighbor] = depth[cell] + 1
                    queue.append(neighbor)

        shade = pygame.Surface((C.GRID_W, C.GRID_H))
        shade.fill((188, 188, 188))
        for (x, y), level in depth.items():
            gradient = depth.get((x + 1, y + 1), 0) - depth.get(
                (x - 1, y - 1), 0
            )
            light = max(123, min(255, 205 + level * 9 + gradient * 14))
            shade.set_at((x, y), (light, light, light))
        rock = self.rock.copy()
        rock.blit(
            pygame.transform.smoothscale(shade, self.size),
            (0, 0),
            special_flags=pygame.BLEND_RGB_MULT,
        )
        return rock


def _rotor_frame(phase, active):
    """@brief Рисует ориентированный вправо дрон с заданной фазой вращения винтов.

    @param phase Фаза вращения винтов.
    @param active Признак активного состояния.
    @return Кадр размером 34 на 34 пикселя.
    """
    surface = pygame.Surface((76, 76), pygame.SRCALPHA)
    rotors = ((17, 17), (59, 17), (17, 59), (59, 59))
    shell = (229, 241, 235) if active else (146, 150, 145)
    arms = (172, 187, 180) if active else (102, 105, 103)
    blade = (225, 236, 231, 218) if active else (156, 161, 156, 235)
    for x, y in rotors:
        pygame.draw.line(surface, (14, 22, 24), (38, 38), (x, y), 9)
        pygame.draw.line(surface, arms, (38, 38), (x, y), 5)
    for index, (x, y) in enumerate(rotors):
        pygame.draw.circle(surface, (16, 28, 29, 200), (x, y), 13)
        pygame.draw.circle(surface, (146, 174, 167, 224), (x, y), 12, 2)
        angle = (phase + index * 0.6) * (-1 if index % 2 else 1)
        dx, dy = math.cos(angle) * 10, math.sin(angle) * 10
        pygame.draw.line(surface, blade, (x - dx, y - dy), (x + dx, y + dy), 4)
        pygame.draw.circle(surface, (43, 56, 54), (x, y), 4)
    pygame.draw.ellipse(surface, (17, 24, 24), (22, 26, 35, 25))
    pygame.draw.ellipse(surface, shell, (24, 28, 30, 20))
    pygame.draw.ellipse(surface, (125, 151, 147), (30, 30, 11, 16))
    pygame.draw.circle(surface, AMBER if active else DANGER, (49, 38), 4)
    return pygame.transform.smoothscale(surface, (34, 34))


class MapRenderer:
    """@brief Отрисовка общей карты и карты отдельного аппарата."""
    def __init__(self, fonts, layout):
        """@brief Подготавливает графические ресурсы карты.

        @param fonts Набор шрифтов.
        @param layout Компоновка окна.
        """
        self.fonts = fonts
        self.terrain = Terrain()
        self.layout = None
        self.rotors = [_rotor_frame(i * math.pi / 12, True) for i in range(12)]
        self.still = _rotor_frame(0, False)
        self.reflow(layout)

    def reflow(self, layout):
        """@brief Обновляет поверхности карты после изменения компоновки.

        @param layout Компоновка окна.
        """
        size = layout.map.size
        if self.layout is None or size != self.layout.map.size:
            self.surface = pygame.Surface(size).convert()
            self.layer = pygame.Surface(size, pygame.SRCALPHA)
            self.terrain.resize(size)
        self.layout = layout

    def draw(
        self,
        screen,
        world,
        drones,
        params,
        selected=None,
        view=None,
        layers=None,
        edit_cell=None,
    ):
        """@brief Собирает выбранные слои карты и выводит их на экран.

        @param screen Поверхность вывода.
        @param world Модель среды.
        @param drones Список дронов.
        @param params Параметры симуляции.
        @param selected Выбранный дрон или None.
        @param view Дрон для локального просмотра или None для общей карты.
        @param layers Настройки видимости слоёв.
        @param edit_cell Клетка под указателем при редактировании.
        """
        layers = layers or {}
        canvas = self.surface
        canvas.blit(
            self.terrain.draw(
                world.mountain_cells, world.params["seed_mountains"]
            ),
            (0, 0),
        )

        visible = visible_drones(drones, view, world, params["comm_radius"])
        if view is None:
            self._coverage(world)
        else:
            self._local_coverage(view, world, params["strategy"])

        if layers.get("grid"):
            self._grid()
        if layers.get("sectors") and params["strategy"] == "zones":
            self._sector(view or selected, drones)
        if layers.get("links") and params["strategy"] == "zones":
            self._links(visible, world, params["comm_radius"])
        if layers.get("sensor") and selected in visible and selected.alive:
            center = self.layout.world_to_map(selected.x, selected.y)
            radius = self.layout.world_to_map(params["sensor"], 0)[0]
            pygame.draw.circle(canvas, ACCENT, center, radius, width=1)

        self._targets(world, view)
        self._drones(visible, world.sim_time, view or selected)

        if edit_cell is not None:
            pygame.draw.rect(
                canvas,
                (241, 247, 229),
                self.layout.cell_rect(*edit_cell),
                width=2,
            )
        screen.blit(canvas, self.layout.map)
        pygame.draw.rect(screen, BORDER, self.layout.map, width=1)

    def _coverage(self, world):
        """@brief Отмечает территорию, обследованную всем роем.

        @param world Модель среды.
        """
        self.layer.fill((0, 0, 0, 0))
        for cy, row in enumerate(world.covered):
            for cx, surveyed in enumerate(row):
                if surveyed:
                    self.layer.fill(
                        (54, 209, 177, 60), self.layout.cell_rect(cx, cy)
                    )
        for cx, cy in world.seen_mountains:
            self.layer.fill((255, 216, 158, 36), self.layout.cell_rect(cx, cy))
        self.surface.blit(self.layer, (0, 0))

    def _local_coverage(self, drone, world, strategy):
        """@brief Отображает покрытие по сведениям конкретного дрона.

        @param drone Рассматриваемый дрон.
        @param world Модель среды.
        @param strategy Стратегия поиска.
        """
        if strategy == "random":
            cells = drone.visible_cells(world)
        else:
            cells = (
                (cx, cy)
                for cy, row in enumerate(drone.map)
                for cx, known in enumerate(row)
                if known
            )
        self.layer.fill((12, 26, 29, 255))
        for cx, cy in cells:
            color = (
                (255, 230, 173, 18)
                if world.mountains[cy][cx]
                else (54, 209, 177, 60)
            )
            self.layer.fill(color, self.layout.cell_rect(cx, cy))
        self.surface.blit(self.layer, (0, 0))

    def _grid(self):
        """@brief Наносит границы клеток на карту."""
        self.layer.fill((0, 0, 0, 0))
        map_width, map_height = self.layout.map.size
        for col in range(1, C.GRID_W):
            x, _ = self.layout.world_to_map(col * C.CELL_SIZE, 0)
            pygame.draw.line(
                self.layer, (220, 238, 223, 64), (x, 0), (x, map_height)
            )
        for row in range(1, C.GRID_H):
            _, y = self.layout.world_to_map(0, row * C.CELL_SIZE)
            pygame.draw.line(
                self.layer, (220, 238, 223, 64), (0, y), (map_width, y)
            )
        self.surface.blit(self.layer, (0, 0))

    def _sector(self, selected, drones):
        """@brief Рисует границы поисковых секторов.

        @param selected Выбранный дрон или None.
        @param drones Список дронов.
        """
        self.layer.fill((0, 0, 0, 0))
        center = pygame.Vector2(
            self.layout.map.width / 2, self.layout.map.height / 2
        )
        color = (164, 224, 249, 208 if selected else 90)
        diagonal = math.ceil(math.hypot(*self.layout.map.size))
        for drone in [selected] if selected else drones:
            # Every sector has a common edge with the next one.
            offsets = (-0.5, 0.5) if selected else (-0.5,)
            for offset in offsets:
                angle = drone.sector_angle + offset * drone.sector_span
                direction = pygame.Vector2(math.cos(angle), math.sin(angle))
                for distance in range(0, diagonal, 17):
                    start = center + direction * distance
                    pygame.draw.line(
                        self.layer, color, start, start + direction * 9, 1
                    )
        self.surface.blit(self.layer, (0, 0))

    def _links(self, visible, world, radius):
        """@brief Соединяет линиями видимые пары в пределах связи.

        @param visible Отображаемые аппараты.
        @param world Модель среды.
        @param radius Радиус связи в единицах модели.
        """
        active = [d for d in visible if d.alive]
        self.layer.fill((0, 0, 0, 0))
        for next_index, a in enumerate(active, start=1):
            for b in active[next_index:]:
                if connected(a, b, world, radius):
                    pygame.draw.aaline(
                        self.layer,
                        (106, 239, 212, 170),
                        self.layout.world_to_map(a.x, a.y),
                        self.layout.world_to_map(b.x, b.y),
                    )
        self.surface.blit(self.layer, (0, 0))

    def _targets(self, world, view):
        """@brief Отмечает объекты с учётом выбранной карты и состояния поиска.

        @param world Модель среды.
        @param view Дрон для локального просмотра или None для общей карты.
        """
        if view is None:
            targets = ((t["x"], t["y"], t["found"]) for t in world.targets)
        else:
            targets = (
                (x, y, world.targets[index]["found"])
                for index, (x, y) in view.known_targets.items()
            )
        for x, y, found in targets:
            px, py = self.layout.world_to_map(x, y)
            color = ACCENT if found else AMBER
            points = (
                (px, py - 9),
                (px + 8, py - 1),
                (px, py + 7),
                (px - 8, py - 1),
            )
            pygame.draw.polygon(self.surface, CANVAS, points)
            pygame.draw.polygon(self.surface, color, points, width=2)
            pygame.draw.circle(self.surface, color, (px, py - 1), 2)

    def _drones(self, drones, seconds, selected):
        """@brief Рисует аппараты, их номера и выделение выбранного дрона.

        @param drones Список дронов.
        @param seconds Модельное время в секундах.
        @param selected Выбранный дрон или None.
        """
        label_rects = []
        order = sorted(drones, key=lambda d: (d is selected, d.alive))
        # The simulation starts every drone in the same position.
        stacks = {self.layout.world_to_map(d.x, d.y): d for d in order}
        for position, drone in stacks.items():
            if drone is selected:
                pygame.draw.circle(self.surface, ACCENT, position, 19, width=2)
            frame = self.rotors[
                (int(seconds * 44) + 3 * drone.id) % len(self.rotors)
            ]
            sprite = pygame.transform.rotozoom(
                frame if drone.alive else self.still,
                -math.degrees(drone.angle),
                1,
            )
            self.surface.blit(sprite, sprite.get_rect(center=position))
            if not drone.alive:
                pygame.draw.circle(self.surface, (49, 30, 30), position, 7)
                x, y = position
                pygame.draw.line(
                    self.surface, DANGER, (x - 3, y - 3), (x + 3, y + 3), 2
                )
                pygame.draw.line(
                    self.surface, DANGER, (x - 3, y + 3), (x + 3, y - 3), 2
                )

        # At launch, overlapping labels give priority to the selection.
        for drone in reversed(order):
            x, y = self.layout.world_to_map(drone.x, drone.y)
            tag = pygame.Rect(x - 19, y + 18, 39, 18).clamp(
                self.surface.get_rect()
            )
            if tag.collidelist(label_rects) < 0:
                label_rects.append(tag)
                pygame.draw.rect(self.surface, CANVAS, tag, border_radius=5)
                color = TEXT if drone.alive else DANGER
                label(
                    self.surface,
                    self.fonts.mono,
                    drone_name(drone),
                    tag.center,
                    color,
                    "center",
                )
