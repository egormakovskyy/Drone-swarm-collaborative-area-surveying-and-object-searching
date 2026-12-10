import pygame
import config as C

TEXT = (20, 20, 20)
PANEL_BG = (238, 238, 238)
BORDER = (120, 120, 120)
FIELD_BG = (255, 255, 255)
CHANGED = (255, 240, 150)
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
        self.focus_seed = False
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

        for key, label in [("n_drones", "Дронов"), ("n_targets", "Целей")]:
            self.buttons[key] = pygame.Rect(pad, y, W - 2 * pad - 70, 28)
            self.buttons[f"{key}_minus"] = pygame.Rect(W - pad - 66, y, 30, 28)
            self.buttons[f"{key}_plus"]  = pygame.Rect(W - pad - 32, y, 30, 28)
            y += 34

        self.buttons["seed"] = pygame.Rect(pad, y, W - 2 * pad, 28)
        y += 36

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

    def handle_event(self, e, paused, finished):
        if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            mx, my = e.pos
            if self.rect.collidepoint((mx, my)):
                self.focus_seed = self.buttons["seed"].collidepoint((mx, my))
            else:
                self.focus_seed = False

            for s, r in self.buttons["strategy"]:
                if r.collidepoint((mx, my)):
                    self.params["strategy"] = s
                    return None
            if self.buttons["boids"].collidepoint((mx, my)):
                self.params["use_boids"] = not self.params["use_boids"]
                return None

            if self.buttons["n_drones_minus"].collidepoint((mx, my)):
                self.params["n_drones"] = max(1, self.params["n_drones"] - 1)
            elif self.buttons["n_drones_plus"].collidepoint((mx, my)):
                self.params["n_drones"] = min(10, self.params["n_drones"] + 1)
            elif self.buttons["n_targets_minus"].collidepoint((mx, my)):
                self.params["n_targets"] = max(1, self.params["n_targets"] - 1)
            elif self.buttons["n_targets_plus"].collidepoint((mx, my)):
                self.params["n_targets"] = min(3, self.params["n_targets"] + 1)

            for key, (lo, hi) in C.LIMITS.items():
                if f"{key}_minus" in self.buttons and \
                   self.buttons[f"{key}_minus"].collidepoint((mx, my)):
                    step = (hi - lo) / 20
                    self.params[key] = max(lo, round(self.params[key] - step, 3))
                elif f"{key}_plus" in self.buttons and \
                     self.buttons[f"{key}_plus"].collidepoint((mx, my)):
                    step = (hi - lo) / 20
                    self.params[key] = min(hi, round(self.params[key] + step, 3))

            if self.buttons["pause"].collidepoint((mx, my)):
                return "pause"
            if self.buttons["apply"].collidepoint((mx, my)):
                if paused or finished:
                    return "apply"
                return None
            if self.buttons["restart"].collidepoint((mx, my)):
                return "restart"
            return None

        if e.type == pygame.KEYDOWN:
            if self.focus_seed:
                if e.key == pygame.K_BACKSPACE:
                    self.params["seed"] = self.params["seed"][:-1]
                elif pygame.K_0 <= e.key <= pygame.K_9:
                    self.params["seed"] += chr(e.key)
                return None
            if e.key in (pygame.K_KP1, pygame.K_KP2, pygame.K_KP3):
                self.params["strategy"] = C.STRATEGY_ORDER[e.key - pygame.K_KP1]
            elif e.key in (pygame.K_1, pygame.K_2, pygame.K_3):
                self.params["strategy"] = C.STRATEGY_ORDER[e.key - pygame.K_1]
            elif e.key == pygame.K_b:
                self.params["use_boids"] = not self.params["use_boids"]
            elif e.key == pygame.K_LEFT:
                self.params["n_drones"] = max(1, self.params["n_drones"] - 1)
            elif e.key == pygame.K_RIGHT:
                self.params["n_drones"] = min(10, self.params["n_drones"] + 1)
            elif e.key == pygame.K_DOWN:
                self.params["n_targets"] = max(1, self.params["n_targets"] - 1)
            elif e.key == pygame.K_UP:
                self.params["n_targets"] = min(3, self.params["n_targets"] + 1)
            elif e.key == pygame.K_SPACE:
                return "pause"
        return None

    def _field(self, name, label, value_str, changed):
        s = self.screen
        box = self.buttons[name]
        pygame.draw.rect(s, CHANGED if changed else FIELD_BG, box, border_radius=4)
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

        self._field("n_drones", "Дронов", str(self.params["n_drones"]),
                    self.params["n_drones"] != self.applied["n_drones"])
        self._field("n_targets", "Целей", str(self.params["n_targets"]),
                    self.params["n_targets"] != self.applied["n_targets"])

        box = self.buttons["seed"]
        changed = self.params["seed"] != self.applied["seed"]
        color = FOCUS_BG if self.focus_seed else (CHANGED if changed else FIELD_BG)
        pygame.draw.rect(s, color, box, border_radius=4)
        pygame.draw.rect(s, BORDER, box, 1, border_radius=4)
        seed_txt = self.params["seed"] or "(случайно)"
        s.blit(self.font.render(f"Сид: {seed_txt}", True, TEXT),
               (box.x + 10, box.y + 4))

        pygame.draw.line(s, (30, 30, 30), (12, self.spec_sep_y),
                         (C.LEFT_W - 12, self.spec_sep_y), 2)
        for key, label in self.spec_fields:
            v = self.params[key]
            if key == "p_fail":
                vs = f"{v:.4f}"
            elif key in ("quarantine", "comm_interval"):
                vs = f"{v:.2f} с"
            else:
                vs = f"{v:.1f}"
            self._field(key, label, vs, self.params[key] != self.applied[key])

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