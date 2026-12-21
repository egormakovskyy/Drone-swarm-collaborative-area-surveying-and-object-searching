"""@file
@brief Управление миссией, настройками и отображением статистики.
"""

import pygame

import config as C
from render import (
    ACCENT,
    AMBER,
    BORDER,
    CANVAS,
    DANGER,
    FIELD,
    MUTED,
    PANEL,
    TEXT,
    clock_text,
    connected,
    drone_name,
    label,
    map_counts,
    panel,
    visible_drones,
)

FIELD_LABELS = {
    "n_drones": "Дронов",
    "n_targets": "Объектов",
    "mountain_pct": "Горы, %",
    "seed_mountains": "Сид гор",
    "seed_targets": "Сид целей",
    "speed": "Скорость",
    "sensor": "Радиус сенсора",
    "comm_radius": "Радиус связи",
    "comm_interval": "Обмен, с",
    "p_fail": "Шанс отказа/с",
    "quarantine": "Защита старта, с",
}

LAYER_LABELS = {
    "grid": "Сетка",
    "sectors": "Секторы",
    "links": "Связь",
    "sensor": "Сенсор",
}
SEED_FIELDS = ("seed_mountains", "seed_targets")
FINISH_MESSAGES = {
    "targets": "Все объекты найдены",
    "all_dead": "Все дроны вышли из строя",
    "manual": "Остановлено пользователем",
}


class MissionUI:
    """@brief Панели управления симуляцией и наблюдения за миссией."""
    def __init__(self, screen, fonts, defaults, layout):
        """@brief Создаёт элементы управления и хранит редактируемые и применённые параметры.

        @param screen Поверхность вывода.
        @param fonts Набор шрифтов.
        @param defaults Исходные настройки.
        @param layout Компоновка окна.
        """
        self.fonts = fonts
        self.mouse = (0, 0)
        self.fullscreen = False
        self.params, self.applied = dict(defaults), dict(defaults)
        self.ranges = {
            "n_drones": (1, 10, 1),
            "n_targets": (1, 11, 1),
            "mountain_pct": (0, C.MOUNTAIN_PCT_MAX, 5),
        }
        self.ranges.update(
            {
                key: (lo, hi, (hi - lo) / 20)
                for key, (lo, hi) in C.LIMITS.items()
            }
        )
        self.time_scale = 1
        self.layers = {
            "grid": False,
            "sectors": True,
            "links": True,
            "sensor": False,
        }
        self.focus = None
        self.typed_field = None
        self.typed = ""
        self.journal_offset = 0
        self.reflow(screen, layout)

    def reflow(self, screen, layout):
        """@brief Пересчитывает расположение элементов после изменения размеров окна.

        @param screen Поверхность вывода.
        @param layout Компоновка окна.
        """
        self.screen, self.layout = screen, layout
        width, _ = layout.size
        left, right = layout.left, layout.right
        x = left.x + 12
        self.header = {
            "pause": pygame.Rect(width - 501, 23, 102, 34),
            "apply": pygame.Rect(width - 389, 23, 78, 34),
            "restart": pygame.Rect(width - 301, 23, 130, 34),
            "fullscreen": pygame.Rect(width - 161, 23, 145, 34),
        }
        self.strategy_buttons = {
            key: pygame.Rect(x + index * 74, left.y + 36, 70, 28)
            for index, key in enumerate(C.STRATEGY_ORDER)
        }
        self.fields = {
            key: pygame.Rect(x, left.y + 107 + index * 30, 220, 26)
            for index, key in enumerate(FIELD_LABELS)
        }
        self.layer_buttons = {
            key: pygame.Rect(
                x + index % 2 * 112, left.y + 487 + index // 2 * 29, 108, 24
            )
            for index, key in enumerate(LAYER_LABELS)
        }
        self.boids_rect = pygame.Rect(x, left.y + 71, 220, 27)
        self.speed_rect = pygame.Rect(x, left.y + 443, 220, 28)
        self.reset_rect = pygame.Rect(x, left.y + 542, 220, 25)
        self.drone_view_rect = pygame.Rect(right.right - 133, 476, 119, 29)
        self.journal_rect = pygame.Rect(
            right.x + 14, 558, right.width - 28, right.bottom - 558
        )
        self.journal_rows = self.journal_rect.height // 25

    def apply(self):
        """@brief Завершает ввод и сохраняет настройки текущего запуска.

        @return Копия применённых параметров.
        """
        self._commit()
        self.applied = dict(self.params)
        return dict(self.applied)

    def restore_applied(self):
        """@brief Возвращает поля к последним применённым значениям."""
        self.params = dict(self.applied)

    def reset_journal(self):
        """@brief Сбрасывает прокрутку журнала на исходную позицию."""
        self.journal_offset = 0

    @staticmethod
    def _steppers(rect):
        """@brief Определяет области кнопок уменьшения и увеличения.

        @param rect Границы элемента в пикселях.
        @return Два прямоугольника кнопок.
        """
        return (
            pygame.Rect(rect.right - 56, rect.y + 4, 24, rect.height - 8),
            pygame.Rect(rect.right - 28, rect.y + 4, 24, rect.height - 8),
        )

    def _drone_slots(self, drones):
        """@brief Располагает номера дронов рядами по пять.

        @param drones Список дронов.
        @return Итератор пар из дрона и прямоугольника его кнопки.
        """
        for index, drone in enumerate(drones):
            yield (
                drone,
                pygame.Rect(
                    self.layout.right.x + 14 + index % 5 * 54,
                    372 + index // 5 * 33,
                    49,
                    28,
                ),
            )

    def _hover_field(self):
        """@brief Определяет поле под курсором.

        @return Ключ настройки или None.
        """
        return next(
            (
                key
                for key, rect in self.fields.items()
                if rect.collidepoint(self.mouse)
            ),
            None,
        )

    def _set(self, key, value):
        """@brief Присваивает настройке значение с учётом допустимых границ.

        @param key Ключ настройки.
        @param value Новое значение настройки.
        """
        lo, hi, _ = self.ranges[key]
        value = min(hi, max(lo, value))
        self.params[key] = (
            int(round(value)) if isinstance(lo, int) else round(value, 4)
        )

    def _change(self, key, direction):
        """@brief Изменяет параметр на шаг в заданном направлении.

        @param key Ключ настройки.
        @param direction Направление изменения.
        """
        if key == "time":
            index = C.TIME_SCALES.index(self.time_scale) + direction
            self.time_scale = C.TIME_SCALES[
                max(0, min(len(C.TIME_SCALES) - 1, index))
            ]
        else:
            self._set(key, self.params[key] + direction * self.ranges[key][2])

    def _commit(self):
        """@brief Завершает редактирование поля и обрабатывает введённое значение."""
        key = self.typed_field
        if key in SEED_FIELDS:
            self.params[key] = self.typed
        elif key is not None:
            try:
                self._set(key, float(self.typed.replace(",", ".")))
            except ValueError:
                pass
        self.typed_field, self.typed = None, ""

    def handle_event(self, e, paused, world, drones, selected, journal, view=None):
        """@brief Обрабатывает ввод и определяет команду для основного цикла.

        @details Нажатие средней кнопки по аппарату или его номеру позволяет запросить
        ручной отказ во время паузы.

        @param e Событие Pygame.
        @param paused Признак паузы.
        @param world Модель среды.
        @param drones Список дронов.
        @param selected Выбранный дрон или None.
        @param journal Журнал событий миссии.
        @param view Дрон для локального просмотра или None для общей карты.
        @return Пара из команды и аргумента либо None.
        """
        stopped = paused or world.finished
        hover = self._hover_field()
        if (
            self.typed_field
            and self.focus is None
            and self.typed_field != hover
        ):
            self._commit()
        if e.type == pygame.MOUSEWHEEL and self.journal_rect.collidepoint(
            self.mouse
        ):
            max_offset = max(0, len(journal) - self.journal_rows)
            self.journal_offset = min(
                max_offset, max(0, self.journal_offset + e.y)
            )
        if (
            e.type == pygame.MOUSEBUTTONDOWN
            and e.button == pygame.BUTTON_MIDDLE
            and paused
            and not world.finished
        ):
            if self.layout.map.collidepoint(e.pos):
                visible = visible_drones(
                    drones, view, world, self.applied["comm_radius"]
                )
                drone = self.layout.drone_at(
                    e.pos, visible, selected, include_failed=True
                )
                if drone is not None and drone.alive:
                    return "fail", drone
            else:
                for drone, rect in self._drone_slots(drones):
                    if drone.alive and rect.collidepoint(e.pos):
                        return "fail", drone
        if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            return self._click(
                e.pos, stopped, world.finished, drones, selected
            )
        if e.type == pygame.KEYDOWN:
            return self._key(e, hover)
        return None

    def _click(self, pos, stopped, finished, drones, selected):
        """@brief Обрабатывает щелчок по кнопкам и полям панели.

        @param pos Позиция в пикселях.
        @param stopped Признак остановки движения.
        @param finished Признак завершения миссии.
        @param drones Список дронов.
        @param selected Выбранный дрон или None.
        @return Команда с аргументом или None.
        """
        self._commit()
        self.focus = None
        for name, rect in self.header.items():
            if rect.collidepoint(pos):
                if (name == "apply" and not stopped) or (
                    name == "pause" and finished
                ):
                    return None
                return name, None
        if (
            self.drone_view_rect.collidepoint(pos)
            and selected
            and selected.alive
            and not finished
        ):
            return "view", selected
        for drone, rect in self._drone_slots(drones):
            if rect.collidepoint(pos):
                return "select", drone

        for key, rect in self.fields.items():
            if rect.collidepoint(pos):
                if key not in self.ranges or not self._click_stepper(
                    rect, pos, key
                ):
                    self.focus = key
                return None
        for key, rect in self.strategy_buttons.items():
            if rect.collidepoint(pos):
                self.params["strategy"] = key
                return None
        if self.boids_rect.collidepoint(pos):
            self.params["use_boids"] = not self.params["use_boids"]
        self._click_stepper(self.speed_rect, pos, "time")
        for key, rect in self.layer_buttons.items():
            if rect.collidepoint(pos):
                self.layers[key] = not self.layers[key]
        if stopped and self.reset_rect.collidepoint(pos):
            return "reset_map", None
        return None

    def _click_stepper(self, rect, pos, key):
        """@brief Проверяет попадание в кнопки изменения параметра и обрабатывает нажатие.

        @param rect Границы элемента в пикселях.
        @param pos Позиция в пикселях.
        @param key Ключ настройки.
        @return True при попадании в кнопку.
        """
        for direction, button in zip((-1, 1), self._steppers(rect)):
            if button.collidepoint(pos):
                self._change(key, direction)
                return True
        return False

    def _key(self, e, hover):
        """@brief Обрабатывает клавиши управления и редактирования.

        @param e Событие Pygame.
        @param hover Поле под курсором.
        @return Команда с аргументом либо None.
        """
        if e.key == pygame.K_SPACE:
            return "pause", None

        scan = getattr(e, "scancode", 0)
        if scan in (pygame.KSCAN_MINUS, pygame.KSCAN_KP_MINUS):
            self._change("time", -1)
            return None
        if scan in (pygame.KSCAN_EQUALS, pygame.KSCAN_KP_PLUS):
            self._change("time", 1)
            return None
        key = self.focus or hover
        if key is not None:
            self._input(key, e)
            return None

        strategies = (pygame.K_1, pygame.K_2, pygame.K_3)
        keypad = (pygame.K_KP1, pygame.K_KP2, pygame.K_KP3)
        if e.key in strategies:
            self.params["strategy"] = C.STRATEGY_ORDER[strategies.index(e.key)]
        elif e.key in keypad:
            self.params["strategy"] = C.STRATEGY_ORDER[keypad.index(e.key)]
        elif scan == pygame.KSCAN_B or e.key == pygame.K_b:
            self.params["use_boids"] = not self.params["use_boids"]
        elif e.key in (pygame.K_LEFT, pygame.K_RIGHT):
            self._change("n_drones", -1 if e.key == pygame.K_LEFT else 1)
        elif e.key in (pygame.K_DOWN, pygame.K_UP):
            self._change("n_targets", -1 if e.key == pygame.K_DOWN else 1)
        return None

    def _input(self, key, e):
        """@brief Обновляет строку ввода числового параметра.

        @param key Ключ настройки.
        @param e Событие Pygame.
        """
        char = getattr(e, "unicode", "")
        if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self._commit()
            self.focus = None
            return
        if key in self.ranges and e.key in (
            pygame.K_LEFT,
            pygame.K_RIGHT,
            pygame.K_DOWN,
            pygame.K_UP,
        ):
            self._commit()
            self._change(
                key, -1 if e.key in (pygame.K_LEFT, pygame.K_DOWN) else 1
            )
            return
        if e.key == pygame.K_DELETE:
            self.typed_field, self.typed = key, ""
        elif e.key == pygame.K_BACKSPACE:
            if self.typed_field != key:
                self.typed = str(self.params[key])
            self.typed_field, self.typed = key, self.typed[:-1]
        elif len(char) == 1 and (
            char in "0123456789" or (key in self.ranges and char in ".,")
        ):
            if self.typed_field != key:
                self._commit()
                self.typed = (
                    self.params[key]
                    if key in SEED_FIELDS and not self.focus
                    else ""
                )
            self.typed_field = key
            self.typed = (self.typed + char)[:9]

    def draw(self, world, drones, paused, selected, view, journal):
        """@brief Отрисовывает панели управления, показатели и подсказки.

        @param world Модель среды.
        @param drones Список дронов.
        @param paused Признак паузы.
        @param selected Выбранный дрон или None.
        @param view Дрон для локального просмотра или None для общей карты.
        @param journal Журнал событий миссии.
        """
        self._draw_header(world, paused)
        self._draw_left(paused or world.finished)
        self._draw_right(world, drones, selected, view, journal)
        self._draw_map_labels(world, view)
        self._draw_help()

    def _button(
        self,
        rect,
        title,
        *,
        active=False,
        primary=False,
        enabled=True,
        small=False,
    ):
        """@brief Рисует кнопку с учётом её состояния.

        @param rect Границы элемента в пикселях.
        @param title Подпись элемента.
        @param active Признак активного состояния.
        @param primary Выделить как основную кнопку.
        @param enabled Доступность кнопки.
        @param small Использовать уменьшенный шрифт.
        """
        mouse = self.mouse
        fill = FIELD
        text = TEXT if enabled else MUTED
        if enabled and (active or primary):
            fill = (38, 74, 68) if active else ACCENT
            text = ACCENT if active else CANVAS
        if enabled and rect.collidepoint(mouse):
            fill = tuple(min(255, value + 12) for value in fill)
        panel(self.screen, rect, fill, radius=7)
        font = self.fonts.small if small else self.fonts.body
        label(self.screen, font, title, rect.center, text, "center")

    def _draw_header(self, world, paused):
        """@brief Выводит состояние миссии, время и основные команды.

        @param world Модель среды.
        @param paused Признак паузы.
        """
        screen, f = self.screen, self.fonts
        width, _ = self.layout.size
        pygame.draw.rect(screen, PANEL, (0, 0, width, 74))
        pygame.draw.line(screen, BORDER, (0, 73), (width, 73))
        icon = pygame.Rect(16, 19, 42, 42)
        panel(screen, icon, (33, 62, 59), radius=11)
        for x in (29, 45):
            for y in (32, 48):
                pygame.draw.line(screen, ACCENT, (37, 40), (x, y), 2)
                pygame.draw.circle(screen, ACCENT, (x, y), 4, width=1)
        pygame.draw.circle(screen, ACCENT, (37, 40), 4)
        label(screen, f.title, "Поиск в горах", (72, 13))
        name = self.applied["strategy"]
        if self.applied["use_boids"]:
            name += " · Boids"
        label(screen, f.small, name, (73, 44), MUTED)
        if world.finished:
            state, color = "Завершено", ACCENT
        elif paused:
            state, color = "Пауза", AMBER
        else:
            state, color = "Выполняется", ACCENT
        state_rect = pygame.Rect(width - 777, 23, 134, 34)
        panel(screen, state_rect, FIELD, radius=8)
        pygame.draw.circle(screen, color, (state_rect.x + 13, 40), 4)
        label(screen, f.body, state, (state_rect.x + 25, 30), color)
        label(screen, f.small, "Модельное время", (width - 624, 19), MUTED)
        label(screen, f.heading, clock_text(world.sim_time), (width - 624, 33))
        self._button(
            self.header["pause"],
            "Продолжить" if paused else "Пауза",
            enabled=not world.finished,
        )
        self._button(
            self.header["apply"],
            "Старт",
            primary=True,
            enabled=paused or world.finished,
        )
        self._button(self.header["restart"], "Перезапуск")
        title = "В окно · F11" if self.fullscreen else "Во весь экран · F11"
        self._button(self.header["fullscreen"], title, active=self.fullscreen)

    def _draw_left(self, stopped):
        """@brief Рисует левую панель настроек и слоёв карты.

        @param stopped Признак остановки движения.
        """
        screen, f = self.screen, self.fonts
        rect = self.layout.left
        x = rect.x + 12
        panel(screen, rect)
        label(screen, f.heading, "Настройки", (x, rect.y + 10))
        for key, button in self.strategy_buttons.items():
            self._button(
                button, key, active=self.params["strategy"] == key, small=True
            )
        self._draw_switch(
            self.boids_rect, "Стайное движение Boids", self.params["use_boids"]
        )
        self._draw_settings()
        self._draw_value(
            self.speed_rect, "Темп симуляции", f"×{self.time_scale}"
        )
        changed = self.params != self.applied or self.typed_field
        text = "Есть правки · нажми «Старт»" if changed else "Слои карты"
        label(
            screen,
            f.small,
            text,
            (x, rect.y + 474),
            AMBER if changed else MUTED,
        )
        for key, button in self.layer_buttons.items():
            self._draw_switch(button, LAYER_LABELS[key], self.layers[key])
        self._button(
            self.reset_rect, "Сбросить карту · R", enabled=stopped, small=True
        )

    def _draw_settings(self):
        """@brief Выводит редактируемые параметры симуляции."""
        hovered = self._hover_field()
        for key, rect in self.fields.items():
            value = self.params[key]
            if key in SEED_FIELDS:
                value = value or "Авто"
            elif key == "p_fail":
                value = f"{value:.4f}"
            elif key in C.LIMITS:
                value = f"{value:.1f}"
            if self.typed_field == key:
                value = self.typed + "│"
            self._draw_value(
                rect,
                FIELD_LABELS[key],
                value,
                steppers=key in self.ranges,
                highlighted=key in (self.focus, hovered),
            )

    def _draw_value(
        self, rect, title, value, *, steppers=True, highlighted=False
    ):
        """@brief Рисует значение параметра и при необходимости кнопки изменения.

        @param rect Границы элемента в пикселях.
        @param title Подпись элемента.
        @param value Отображаемое значение.
        @param steppers Показывать кнопки изменения.
        @param highlighted Выделить поле.
        """
        screen, f = self.screen, self.fonts
        panel(screen, rect, (35, 62, 65) if highlighted else FIELD, radius=7)
        value_right = rect.right - (63 if steppers else 8)
        value_width = f.mono.size(str(value))[0]
        label_room = value_right - value_width - rect.left - 23
        # Leave enough room for all digits in the numeric entry.
        clip = screen.get_clip()
        label_clip = pygame.Rect(
            rect.x + 7, rect.y, max(0, label_room), rect.height
        )
        screen.set_clip(clip.clip(label_clip))
        label(
            screen,
            f.small,
            title,
            (rect.x + 8, rect.centery),
            MUTED,
            "midleft",
        )
        screen.set_clip(clip)
        label(
            screen,
            f.mono,
            value,
            (value_right, rect.centery),
            TEXT,
            "midright",
        )
        if steppers:
            for button, caption in zip(self._steppers(rect), ("−", "+")):
                self._button(button, caption, small=True)

    def _draw_switch(self, rect, title, checked):
        """@brief Рисует переключатель с подписью.

        @param rect Границы элемента в пикселях.
        @param title Подпись элемента.
        @param checked Состояние переключателя.
        """
        screen, f = self.screen, self.fonts
        panel(
            screen,
            rect,
            FIELD if rect.collidepoint(self.mouse) else PANEL,
            radius=6,
        )
        label(
            screen, f.small, title, (rect.x + 8, rect.centery), TEXT, "midleft"
        )
        toggle = pygame.Rect(rect.right - 35, rect.centery - 7, 26, 14)
        pygame.draw.rect(
            screen,
            (43, 108, 90) if checked else BORDER,
            toggle,
            border_radius=7,
        )
        pygame.draw.circle(
            screen,
            ACCENT if checked else MUTED,
            (toggle.right - 7 if checked else toggle.left + 7, toggle.centery),
            5,
        )

    def _draw_right(self, world, drones, selected, view, journal):
        """@brief Отображает ход миссии, список аппаратов и события.

        @param world Модель среды.
        @param drones Список дронов.
        @param selected Выбранный дрон или None.
        @param view Дрон для локального просмотра или None для общей карты.
        @param journal Журнал событий миссии.
        """
        screen, f = self.screen, self.fonts
        panel(screen, self.layout.right)
        x = self.layout.right.x + 14
        label(screen, f.heading, "Ход миссии", (x, 109))
        covered, free = map_counts(world)
        progress = covered / free if free else 0
        panel(screen, pygame.Rect(x, 145, 266, 109), FIELD, 9)
        label(screen, f.small, "Обследовано", (x + 12, 155), MUTED)
        label(screen, f.metric, f"{progress:.0%}", (x + 11, 171), ACCENT)
        label(
            screen,
            f.small,
            f"{covered} / {free} клеток",
            (x + 254, 211),
            MUTED,
            "midright",
        )
        bar = pygame.Rect(x + 12, 232, 242, 6)
        pygame.draw.rect(screen, BORDER, bar, border_radius=3)
        if progress:
            pygame.draw.rect(
                screen,
                ACCENT,
                (bar.x, bar.y, round(bar.width * progress), bar.height),
                border_radius=3,
            )

        found = sum(target["found"] for target in world.targets)
        active = sum(drone.alive for drone in drones)
        for index, (title, value) in enumerate(
            (
                ("Найдено", f"{found} / {len(world.targets)}"),
                ("Дроны в строю", f"{active} / {len(drones)}"),
            )
        ):
            slot = pygame.Rect(x + index * 137, 266, 129, 63)
            panel(screen, slot, FIELD, 8)
            label(screen, f.small, title, (slot.x + 10, slot.y + 7), MUTED)
            label(screen, f.title, value, (slot.x + 10, slot.y + 23))
        label(screen, f.heading, "Дроны", (x, 344))
        for drone, rect in self._drone_slots(drones):
            fill = (38, 74, 68) if drone is selected else FIELD
            panel(screen, rect, fill, 6)
            color = ACCENT if drone.alive else DANGER
            label(
                screen, f.mono, drone_name(drone), rect.center, color, "center"
            )
        self._draw_drone(world, drones, selected, view)
        self._draw_journal(journal)

    def _draw_drone(self, world, drones, selected, view):
        """@brief Показывает состояние выбранного аппарата и сведения для его стратегии.

        @param world Модель среды.
        @param drones Список дронов.
        @param selected Выбранный дрон или None.
        @param view Дрон для локального просмотра или None для общей карты.
        """
        screen, f = self.screen, self.fonts
        x = self.layout.right.x + 14
        panel(screen, pygame.Rect(x, 445, 266, 69), FIELD, 8)
        if selected is None:
            label(
                screen,
                f.small,
                "Выберите дрон на карте или в списке",
                (x + 10, 468),
                MUTED,
            )
            return
        name = drone_name(selected)
        state = "Активен" if selected.alive else "Отказ"
        strategy = self.applied["strategy"]
        state_y = 469 if strategy == "random" else 452
        label(screen, f.body, f"{name} · {state}", (x + 10, state_y))
        if strategy != "random":
            peers = sum(
                selected.alive
                and d is not selected
                and d.alive
                and connected(selected, d, world, self.applied["comm_radius"])
                for d in drones
            )
            if strategy == "zones":
                info = f"Сектор №{selected.id + 1} · Связь: {peers}"
            else:
                info = f"В зоне связи: {peers}"
            label(screen, f.small, info, (x + 10, 482), MUTED)
        self._button(
            self.drone_view_rect,
            "Общая карта" if view else "Карта дрона",
            active=bool(view),
            enabled=selected.alive and not world.finished,
            small=True,
        )

    def _draw_journal(self, journal):
        """@brief Выводит видимую часть журнала с учётом прокрутки.

        @param journal Журнал событий миссии.
        """
        screen, f = self.screen, self.fonts
        x = self.layout.right.x + 14
        label(screen, f.heading, "Журнал событий", (x, 532))
        if not journal:
            label(
                screen,
                f.small,
                "События появятся после старта",
                (x, 566),
                MUTED,
            )
            return
        end = len(journal) - min(
            self.journal_offset, max(0, len(journal) - self.journal_rows)
        )
        start = max(0, end - self.journal_rows)
        for row, (seconds, message, color) in enumerate(
            list(journal)[start:end]
        ):
            y = 562 + row * 25
            pygame.draw.line(
                screen,
                BORDER,
                (x, y + 23),
                (self.layout.right.right - 14, y + 23),
            )
            label(screen, f.mono, clock_text(seconds), (x, y + 2), color)
            label(screen, f.small, message, (x + 48, y + 1))

    def _draw_map_labels(self, world, view):
        """@brief Размещает название текущей карты и условные обозначения.

        @param world Модель среды.
        @param view Дрон для локального просмотра или None для общей карты.
        """
        screen, f = self.screen, self.fonts
        rect = self.layout.map
        tag = pygame.Rect(rect.x + 12, rect.y + 12, 143, 29)
        panel(screen, tag, PANEL, 7)
        title = f"Карта {drone_name(view)}" if view else "Общая карта"
        label(screen, f.small, title, tag.center, TEXT, "center")
        legend = pygame.Rect(rect.right - 221, rect.y + 12, 209, 29)
        panel(screen, legend, PANEL, 7)
        for offset, caption, color in (
            (11, "Покрытие", (64, 168, 141)),
            (87, "Объект", AMBER),
            (147, "Найден", ACCENT),
        ):
            x = legend.x + offset
            pygame.draw.circle(screen, color, (x, legend.centery), 3)
            label(
                screen,
                f.small,
                caption,
                (x + 7, legend.centery),
                MUTED,
                "midleft",
            )
        if world.finished:
            box = pygame.Rect(rect.centerx - 172, rect.top + 56, 344, 55)
            panel(screen, box, PANEL, 10)
            reason = FINISH_MESSAGES.get(
                world.finish_reason, "Миссия завершена"
            )
            label(screen, f.heading, reason, box.center, TEXT, "center")

    def _draw_help(self):
        """@brief Показывает подсказки по управлению мышью и клавиатурой."""
        screen, f = self.screen, self.fonts
        rect = self.layout.help
        panel(screen, rect, radius=8)
        x, y = rect.x + 12, rect.y + 9
        label(screen, f.body, "Как начать", (x, y - 2), ACCENT)
        label(
            screen,
            f.small,
            "Выбери стратегию. Клик по числу — ввод. Нажми «Старт».  "
            "Пробел — пауза и продолжение.  Esc — выход.",
            (x + 105, y - 1),
        )
        label(
            screen,
            f.small,
            "На паузе: ЛКМ по дрону — его карта, по клетке — гора.  "
            "ПКМ — объект.  Нажатие колёсика по дрону или его номеру — отказ.  "
            "R — сброс правок.",
            (x + 105, y + 17),
            MUTED,
        )
