import pygame
import config as C

TEXT = (20, 20, 20)
PANEL_BG = (238, 238, 238)
BORDER = (120, 120, 120)
FIELD_BG = (255, 255, 255)
ACCENT = (120, 200, 120)
DISABLED_BTN = (170, 170, 170)
FOCUS_BG = (200, 220, 255)


class LeftPanel:
    def __init__(self, screen, font, font_small, applied_params):
        self.screen = screen
        self.font = font
        self.font_small = font_small
        self.params = dict(applied_params)
        self.applied = dict(applied_params)
        self.rect = pygame.Rect(0, 0, C.LEFT_W, screen.get_height())
        self.time_scale = 1
        self.typed = ""          # набираемое значение
        self.typed_for = None    # поле, в которое идёт ввод
        self.ranges = {"n_drones": (1, 10, 1), "n_targets": (1, 3, 1),
                       "mountain_pct": (0, C.MOUNTAIN_PCT_MAX, 5)}
        for k, (lo, hi) in C.LIMITS.items():
            self.ranges[k] = (lo, hi, (hi - lo) / 20)
        self.buttons = {}
        self._layout()

    def has_changes(self):
        return self.params != self.applied

    def apply(self):
        self.applied = dict(self.params)
        return dict(self.applied)

    def restore_applied(self):
        self.params = dict(self.applied)

    def _layout(self):
        pad = 12
        W = C.LEFT_W
        y = 12

        self.buttons["strategy"] = []
        for s in C.STRATEGY_ORDER:
            r = pygame.Rect(pad, y, W - 2 * pad, 26)
            self.buttons["strategy"].append((s, r))
            y += 30
        y += 4

        self.buttons["boids"] = pygame.Rect(pad, y, W - 2 * pad, 26)
        y += 32

        for key, label in [("n_drones", "Дронов"), ("n_targets", "Целей"),
                           ("mountain_pct", "Горы")]:
            self.buttons[key] = pygame.Rect(pad, y, W - 2 * pad - 70, 28)
            self.buttons[f"{key}_minus"] = pygame.Rect(W - pad - 66, y, 30, 28)
            self.buttons[f"{key}_plus"]  = pygame.Rect(W - pad - 32, y, 30, 28)
            y += 34

        for key in ("seed_mountains", "seed_targets"):
            self.buttons[key] = pygame.Rect(pad, y, W - 2 * pad, 28)
            y += 34

        self.spec_sep_y = y
        y += 10

        self.spec_fields = [
            ("speed",         "Скорость"),
            ("sensor",        "Сенсор"),
            ("comm_radius",   "Радиус связи"),
            ("comm_interval", "Интервал обмена"),
            ("p_fail",        "Шанс отказа/с"),
            ("quarantine",    "Защита на старте"),
        ]
        for key, label in self.spec_fields:
            self.buttons[key] = pygame.Rect(pad, y, W - 2 * pad - 70, 26)
            self.buttons[f"{key}_minus"] = pygame.Rect(W - pad - 66, y, 30, 26)
            self.buttons[f"{key}_plus"]  = pygame.Rect(W - pad - 32, y, 30, 26)
            y += 30

        y += 8
        bw = (W - 4 * pad) // 3
        self.buttons["pause"]   = pygame.Rect(pad,                  y, bw, 40)
        self.buttons["apply"]   = pygame.Rect(pad + bw + pad,       y, bw, 40)
        self.buttons["restart"] = pygame.Rect(pad + 2 * (bw + pad), y, bw, 40)
        y += 48
        self.buttons["time"] = pygame.Rect(pad, y, W - 2 * pad - 70, 28)
        self.buttons["time_minus"] = pygame.Rect(W - pad - 66, y, 30, 28)
        self.buttons["time_plus"] = pygame.Rect(W - pad - 32, y, 30, 28)

    def _hovered(self):
        pos = pygame.mouse.get_pos()
        for s, r in self.buttons["strategy"]:
            if r.collidepoint(pos):
                return "strategy"
        for key in [*self.ranges, "boids", "seed_mountains", "seed_targets"]:
            for name in (key, f"{key}_minus", f"{key}_plus"):
                if name in self.buttons and self.buttons[name].collidepoint(pos):
                    return key
        return None

    def _set(self, key, value):
        lo, hi, step = self.ranges[key]
        value = min(hi, max(lo, value))
        self.params[key] = int(round(value)) if isinstance(lo, int) else round(value, 4)

    def _change(self, key, sign):
        if key == "time":
            scales = C.TIME_SCALES
            i = scales.index(self.time_scale) + sign
            self.time_scale = scales[min(len(scales) - 1, max(0, i))]
        elif key == "strategy":
            order = C.STRATEGY_ORDER
            i = order.index(self.params[key]) + sign
            self.params[key] = order[i % len(order)]
        elif key == "boids":
            self.params["use_boids"] = not self.params["use_boids"]
        elif key in self.ranges:
            self._set(key, self.params[key] + sign * self.ranges[key][2])

    def _commit(self):
        if self.typed_for:
            try:
                self._set(self.typed_for, float(self.typed.replace(",", ".")))
            except ValueError:
                pass
        self.typed, self.typed_for = "", None

    def handle_event(self, e, paused, finished):
        hover = self._hovered()
        # ввод числа применяется по Enter, клику или уходу мыши с поля
        if self.typed_for and (hover != self.typed_for
                               or e.type == pygame.MOUSEBUTTONDOWN):
            self._commit()

        if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            pos = e.pos
            for s, r in self.buttons["strategy"]:
                if r.collidepoint(pos):
                    self.params["strategy"] = s
                    return None
            if self.buttons["boids"].collidepoint(pos):
                self._change("boids", 1)
                return None
            for key in [*self.ranges, "time"]:
                if self.buttons[f"{key}_minus"].collidepoint(pos):
                    self._change(key, -1)
                elif self.buttons[f"{key}_plus"].collidepoint(pos):
                    self._change(key, 1)
            if self.buttons["pause"].collidepoint(pos):
                return "pause"
            if self.buttons["apply"].collidepoint(pos):
                return "apply" if paused or finished else None
            if self.buttons["restart"].collidepoint(pos):
                return "restart"
            return None

        if e.type != pygame.KEYDOWN:
            return None
        if e.key == pygame.K_SPACE:
            return "pause"
        # по скан-коду, чтобы работало и в русской раскладке
        ch = e.unicode
        # клавиши − и + (основной ряд и цифровой блок)
        if e.scancode in (pygame.KSCAN_MINUS, pygame.KSCAN_KP_MINUS):
            self._change("time", -1)
            return None
        if e.scancode in (pygame.KSCAN_EQUALS, pygame.KSCAN_KP_PLUS):
            self._change("time", 1)
            return None

        digit = len(ch) == 1 and ch in "0123456789"
        if hover:
            if hover.startswith("seed"):
                if e.key == pygame.K_BACKSPACE:
                    self.params[hover] = self.params[hover][:-1]
                elif e.key == pygame.K_DELETE:
                    self.params[hover] = ""
                elif digit and len(self.params[hover]) < 9:
                    self.params[hover] += ch
            elif e.key in (pygame.K_LEFT, pygame.K_DOWN):
                self.typed, self.typed_for = "", None
                self._change(hover, -1)
            elif e.key in (pygame.K_RIGHT, pygame.K_UP):
                self.typed, self.typed_for = "", None
                self._change(hover, 1)
            elif hover in self.ranges:
                if digit or ch in (".", ","):
                    self.typed, self.typed_for = (self.typed + ch)[:7], hover
                elif e.key == pygame.K_BACKSPACE:
                    self.typed = self.typed[:-1]
                elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self._commit()
            return None

        # мышь не на параметре — прежние горячие клавиши
        if e.key in (pygame.K_1, pygame.K_2, pygame.K_3):
            self.params["strategy"] = C.STRATEGY_ORDER[e.key - pygame.K_1]
        elif e.key in (pygame.K_KP1, pygame.K_KP2, pygame.K_KP3):
            self.params["strategy"] = C.STRATEGY_ORDER[e.key - pygame.K_KP1]
        elif e.key == pygame.K_b:
            self._change("boids", 1)
        elif e.key == pygame.K_LEFT:
            self._change("n_drones", -1)
        elif e.key == pygame.K_RIGHT:
            self._change("n_drones", 1)
        elif e.key == pygame.K_DOWN:
            self._change("n_targets", -1)
        elif e.key == pygame.K_UP:
            self._change("n_targets", 1)
        return None

    def _field(self, name, label, value_str):
        s = self.screen
        box = self.buttons[name]
        key_hover = self._hovered() == name
        pygame.draw.rect(s, FOCUS_BG if key_hover else FIELD_BG, box, border_radius=4)
        if self.typed_for == name:
            value_str = self.typed + "_"
        pygame.draw.rect(s, BORDER, box, 1, border_radius=4)
        s.blit(self.font.render(f"{label}: {value_str}", True, TEXT),
               (box.x + 8, box.y + 4))
        for k, ch in ((f"{name}_minus", "−"), (f"{name}_plus", "+")):
            rb = self.buttons[k]
            pygame.draw.rect(s, FIELD_BG, rb, border_radius=4)
            pygame.draw.rect(s, BORDER, rb, 1, border_radius=4)
            t = self.font.render(ch, True, TEXT)
            s.blit(t, (rb.x + rb.width // 2 - t.get_width() // 2,
                       rb.y + rb.height // 2 - t.get_height() // 2))

    def _button(self, name, text, enabled, active_color):
        s = self.screen
        r = self.buttons[name]
        color = active_color if enabled else DISABLED_BTN
        pygame.draw.rect(s, color, r, border_radius=6)
        pygame.draw.rect(s, BORDER, r, 1, border_radius=6)
        t = self.font_small.render(text, True, TEXT)
        s.blit(t, (r.x + r.width // 2 - t.get_width() // 2,
                   r.y + r.height // 2 - t.get_height() // 2))

    def draw(self, paused, finished):
        s = self.screen
        pygame.draw.rect(s, PANEL_BG, self.rect)
        pygame.draw.line(s, BORDER, (self.rect.right - 2, 0),
                         (self.rect.right - 2, self.rect.height), 2)
        s.blit(self.font.render("Настройки", True, TEXT), (12, 10))

        for s_name, r in self.buttons["strategy"]:
            selected = (self.params["strategy"] == s_name)
            pygame.draw.rect(s, ACCENT if selected else FIELD_BG, r, border_radius=6)
            pygame.draw.rect(s, BORDER, r, 1, border_radius=6)
            s.blit(self.font.render(s_name, True, TEXT), (r.x + 10, r.y + 4))

        # чекбокс Boids
        rb = self.buttons["boids"]
        pygame.draw.rect(s, FIELD_BG, rb, border_radius=4)
        pygame.draw.rect(s, BORDER, rb, 1, border_radius=4)
        box = pygame.Rect(rb.x + 8, rb.y + 5, 16, 16)
        pygame.draw.rect(s, FIELD_BG, box)
        pygame.draw.rect(s, BORDER, box, 1)
        if self.params["use_boids"]:
            pygame.draw.line(s, TEXT, (box.x + 3, box.y + 8),
                             (box.x + 7, box.y + 12), 2)
            pygame.draw.line(s, TEXT, (box.x + 7, box.y + 12),
                             (box.x + 13, box.y + 4), 2)
        s.blit(self.font.render("Boids", True, TEXT), (rb.x + 30, rb.y + 4))

        self._field("n_drones", "Дронов", str(self.params["n_drones"]))
        self._field("n_targets", "Целей", str(self.params["n_targets"]))
        self._field("mountain_pct", "Горы", f'{self.params["mountain_pct"]}%')

        for key, label in (("seed_mountains", "Сид гор"),
                           ("seed_targets", "Сид целей")):
            box = self.buttons[key]
            color = FOCUS_BG if self._hovered() == key else FIELD_BG
            pygame.draw.rect(s, color, box, border_radius=4)
            pygame.draw.rect(s, BORDER, box, 1, border_radius=4)
            txt = self.params[key] or "(случайно)"
            s.blit(self.font.render(f"{label}: {txt}", True, TEXT),
                   (box.x + 10, box.y + 4))

        pygame.draw.line(s, (30, 30, 30), (12, self.spec_sep_y),
                         (C.LEFT_W - 12, self.spec_sep_y), 2)
        for key, label in self.spec_fields:
            v = self.params[key]
            if key == "p_fail":
                vs = f"{v:.4f}"
            elif key in ("quarantine", "comm_interval"):
                vs = f"{v:.1f}"
            else:
                vs = f"{v:.1f}"
            self._field(key, label, vs)

        self._field("time", "Время", f"x{self.time_scale}")

        self._button("pause", "Продолжить" if paused else "Пауза",
                     enabled=not finished,
                     active_color=(230, 200, 120) if paused else ACCENT)
        self._button("apply", "Старт",
                     enabled=(paused or finished),
                     active_color=ACCENT)
        self._button("restart", "Перезапуск",
                     enabled=True,
                     active_color=(200, 210, 240))

        if self.has_changes():
            s.blit(self.font_small.render("Есть изменения → Старт",
                                          True, (180, 120, 0)),
                   (12, self.rect.height - 22))
        else:
            s.blit(self.font_small.render("Настройки применены",
                                          True, (80, 140, 80)),
                   (12, self.rect.height - 22))