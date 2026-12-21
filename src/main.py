"""@file
@brief Управление симуляцией и обработка событий.
"""

import math
import random
from collections import deque

import pygame

import config as C
from drone import Drone
from render import (
    ACCENT,
    AMBER,
    CANVAS,
    DANGER,
    Fonts,
    MapRenderer,
    Window,
    connected,
    drone_name,
)
from strategies import STRATEGIES
from ui import FINISH_MESSAGES, MissionUI
from world import World


def _parse_seed(s):
    """@brief Разбирает введённое начальное значение генератора.

    @param s Текстовое значение.
    @return Целое число или None при пустом или некорректном вводе.
    """
    if s == "":
        return None
    try:
        return int(s)
    except ValueError:
        return None


def build_scene(applied_params, mountains=None, targets=None):
    """@brief Создаёт рой в центре карты и назначает равные угловые секторы.

    @details Если рельеф или цели не переданы, генерирует их по настройкам сцены.

    @param applied_params Применённые настройки симуляции.
    @param mountains Готовые горные клетки или None для генерации.
    @param targets Координаты объектов или None для генерации.
    @return Пара из модели среды и списка дронов.
    """
    Drone._next_id = 0
    seed_val = _parse_seed(applied_params["seed_targets"])
    world = World(
        seed=seed_val,
        params=dict(applied_params),
        mountain_seed=_parse_seed(applied_params["seed_mountains"]),
    )
    rng = random.Random(seed_val)
    n = applied_params["n_drones"]
    drones = []
    for i in range(n):
        sector_angle = (2 * math.pi * i / n) - math.pi / 2
        sector_span = 2 * math.pi / n
        drones.append(
            Drone(
                C.WORLD_W / 2,
                C.WORLD_H / 2,
                random.Random(rng.random()),
                sector_angle=sector_angle,
                sector_span=sector_span,
            )
        )
    if mountains is None:
        world.generate_mountains(applied_params["mountain_pct"])
    else:
        world.set_mountains(mountains)
    if targets is None:
        world.spawn_targets(applied_params["n_targets"])
    else:
        world.targets = [{"x": x, "y": y, "found": False} for x, y in targets]
    return world, drones


def _scene_params(applied, seeds, keep_map=False, keep_targets=False):
    """@brief Обновляет начальные значения генераторов для восстановления сцены.

    @param applied Настройки из интерфейса.
    @param seeds Обновляемый словарь начальных значений.
    @param keep_map Сохранять прежнее автоматическое значение для гор.
    @param keep_targets Сохранять прежнее автоматическое значение для целей.
    @return Настройки с выбранными значениями генераторов.
    """
    for key, keep in (
        ("seed_mountains", keep_map),
        ("seed_targets", keep_targets),
    ):
        if applied[key]:
            seeds[key] = applied[key]
        elif not (keep and key in seeds):
            seeds[key] = str(random.randrange(10**6))
    return {**applied, **seeds}


def _snapshot(world):
    """@brief Сохраняет геометрию сцены для повторного запуска.

    @param world Модель среды.
    @return Множество горных клеток и список координат целей.
    """
    return set(world.mountain_cells), [(t["x"], t["y"]) for t in world.targets]


def _exchange_maps(world, drones, radius):
    """@brief Объединяет карты каждой пары действующих дронов в пределах прямой связи.

    @details При прямой видимости дроны передают друг другу сведения об обследованных
    клетках, горах и обнаруженных целях.

    @param world Модель среды.
    @param drones Список дронов.
    @param radius Радиус связи в единицах модели.
    @return Множество пар идентификаторов участников обмена.
    """
    links = set()
    active = [d for d in drones if d.alive]
    for next_index, a in enumerate(active, start=1):
        for b in active[next_index:]:
            if connected(a, b, world, radius):
                a.merge_map(b.map)
                b.merge_map(a.map)
                a.merge_mountains(b.mtn_cells)
                b.merge_mountains(a.mtn_cells)
                a.merge_targets(b.known_targets)
                b.merge_targets(a.known_targets)
                links.add((a.id, b.id))
    return links


def _fail_drone(world, drone, journal, *, manual=False):
    """@brief Выводит дрон из строя и записывает время и вид отказа в журнал.

    @param world Модель среды.
    @param drone Рассматриваемый дрон.
    @param journal Журнал событий миссии.
    @param manual Признак отказа по команде пользователя.
    """
    drone.alive = False
    message = f"{drone_name(drone)} вышел из строя"
    if manual:
        message += " (вручную)"
    journal.append((world.sim_time, message, DANGER))


def _check_mission_end(world, drones, journal):
    """@brief Проверяет отказ всего роя даже на паузе и записывает итог завершённой миссии.

    @param world Модель среды.
    @param drones Список дронов.
    @param journal Журнал событий миссии.
    """
    if not world.any_alive(drones):
        world.finished = True
        world.finish_reason = "all_dead"
    if world.finished:
        color = DANGER if world.finish_reason == "all_dead" else ACCENT
        journal.append((world.sim_time, FINISH_MESSAGES[world.finish_reason], color))


def _step_mission(world, drones, params, comm_timer, links, journal):
    """@brief Выполняет один шаг интерактивной миссии.

    @details После проверки отказов активные дроны движутся и обследуют карту. В
    режиме zones по таймеру происходит обмен картами. Затем система проверяет
    обнаружение целей и завершение миссии.

    @param world Модель среды.
    @param drones Список дронов.
    @param params Параметры симуляции.
    @param comm_timer Время с последнего обмена в модельных секундах.
    @param links Пары идентификаторов при прошлом обмене или None до первого обмена.
    @param journal Журнал событий миссии.
    @return Обновлённый таймер обмена и состояние связей.
    """
    if world.sim_time == 0:
        journal.append((world.sim_time, "Миссия началась", ACCENT))

    world.sim_time += C.DT
    now = world.sim_time
    if now > params["quarantine"]:
        for drone in drones:
            if (
                drone.alive
                and world.rng_fail.random() < params["p_fail"] * C.DT
            ):
                _fail_drone(world, drone, journal)
    for drone in drones:
        if drone.alive:
            STRATEGIES[params["strategy"]](
                drone, world, drones, C.DT, use_boids=params["use_boids"]
            )
            drone.sense(world)

    comm_timer += C.DT
    if params["strategy"] == "zones" and comm_timer >= params["comm_interval"]:
        comm_timer = 0.0
        current = _exchange_maps(world, drones, params["comm_radius"])
        if links is not None:
            lost, added = links - current, current - links
            if lost:
                journal.append(
                    (now, f"Связь пропала · пар: {len(lost)}", AMBER)
                )
            if added:
                journal.append(
                    (now, f"Появилась связь · пар: {len(added)}", ACCENT)
                )
        links = current

    found_before = [target["found"] for target in world.targets]
    world.check_targets(drones)
    for index, target in enumerate(world.targets):
        if target["found"] and not found_before[index]:
            journal.append((now, f"Обнаружен объект {index + 1}", ACCENT))
    _check_mission_end(world, drones, journal)
    return comm_timer, links


def main():
    """@brief Запускает окно симуляции и обрабатывает команды пользователя до выхода."""
    window = Window()
    fonts = Fonts()
    clock = pygame.time.Clock()
    renderer = MapRenderer(fonts, window.layout)
    ui = MissionUI(window.canvas, fonts, C.DEFAULTS, window.layout)
    journal = deque(maxlen=120)
    seeds = {}
    world, drones = build_scene(_scene_params(ui.applied, seeds))
    paused = True
    comm_timer = 0.0
    links = None
    running = True
    selected = view = None
    time_acc = 0.0
    custom_map = custom_targets = None
    paint = None

    while running:
        events = pygame.event.get()
        if window.refresh():
            renderer.reflow(window.layout)
            ui.reflow(window.canvas, window.layout)
        ui.mouse = window.position(pygame.mouse.get_pos())
        for event in events:
            if event.type == pygame.QUIT or (
                event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE
            ):
                running = False
                break
            if hasattr(event, "pos"):
                event.pos = window.position(event.pos)
                ui.mouse = event.pos

            stopped = paused or world.finished
            action = ui.handle_event(
                event, paused, world, drones, selected, journal, view
            )
            if event.type == pygame.KEYDOWN:
                if getattr(event, "scancode", 0) == pygame.KSCAN_R and stopped:
                    action = "reset_map", None
                elif event.key == pygame.K_F11:
                    action = "fullscreen", None

            if action is not None:
                name, drone = action
                if name == "fullscreen":
                    window.toggle_fullscreen()
                    renderer.reflow(window.layout)
                    ui.reflow(window.canvas, window.layout)
                    ui.fullscreen = window.fullscreen
                    ui.mouse = window.position(pygame.mouse.get_pos())
                elif name == "pause" and not world.finished:
                    paused = not paused
                elif name == "fail":
                    _fail_drone(world, drone, journal, manual=True)
                    _check_mission_end(world, drones, journal)
                    if view is drone:
                        view = None
                elif name in ("select", "view"):
                    selected = drone
                    if name == "view":
                        view = None if view is selected else selected
                    elif view is not None:
                        view = selected if selected.alive else None
                elif name in ("apply", "restart", "reset_map"):
                    if name == "apply":
                        old = ui.applied
                        applied = ui.apply()
                        if any(
                            old[k] != applied[k]
                            for k in ("mountain_pct", "seed_mountains")
                        ):
                            custom_map = None
                        if any(
                            old[k] != applied[k]
                            for k in ("n_targets", "seed_targets")
                        ):
                            custom_targets = None
                    elif name == "restart":
                        ui.restore_applied()
                    else:
                        custom_map = custom_targets = None
                    reset = name == "reset_map"
                    params = _scene_params(
                        ui.applied,
                        seeds,
                        reset or custom_map is not None,
                        reset or custom_targets is not None,
                    )
                    world, drones = build_scene(
                        params, custom_map, custom_targets
                    )
                    paused, comm_timer, links = reset, 0.0, None
                    selected = view = paint = None
                    journal.clear()
                    ui.reset_journal()
                continue

            if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                paint = None
            layout = window.layout
            if (
                event.type == pygame.MOUSEBUTTONDOWN
                and layout.map.collidepoint(event.pos)
            ):
                x, y = layout.screen_to_world(event.pos)
                if event.button == 1:
                    clicked = (
                        None
                        if world.finished
                        else layout.drone_at(event.pos, drones, selected)
                    )
                    if clicked is not None:
                        selected = clicked
                        if stopped or view is not None:
                            view = clicked
                    elif stopped and view is not None:
                        view = None
                    elif stopped:
                        cx, cy = world.cell_of(x, y)
                        paint = (cx, cy) not in world.mountain_cells
                        if world.set_cell(cx, cy, paint, drones):
                            custom_map, custom_targets = _snapshot(world)
                elif event.button == 3 and stopped and view is None:
                    if world.toggle_target(x, y, drones):
                        custom_map, custom_targets = _snapshot(world)
            if (
                event.type == pygame.MOUSEMOTION
                and paint is not None
                and stopped
                and event.buttons[0]
                and layout.map.collidepoint(event.pos)
            ):
                cell = world.cell_of(*layout.screen_to_world(event.pos))
                if world.set_cell(*cell, paint, drones):
                    custom_map, custom_targets = _snapshot(world)

        if not running:
            break

        if not paused and not world.finished:
            time_acc += ui.time_scale
            while time_acc >= 1.0 and not world.finished:
                time_acc -= 1.0
                comm_timer, links = _step_mission(
                    world, drones, ui.applied, comm_timer, links, journal
                )

        if view is not None and (not view.alive or world.finished):
            view = None
        layout = window.layout
        edit_cell = None
        if (
            (paused or world.finished)
            and view is None
            and layout.map.collidepoint(ui.mouse)
        ):
            edit_cell = world.cell_of(*layout.screen_to_world(ui.mouse))
        window.canvas.fill(CANVAS)
        renderer.draw(
            window.canvas,
            world,
            drones,
            ui.applied,
            selected,
            view,
            ui.layers,
            edit_cell,
        )
        ui.draw(world, drones, paused, selected, view, journal)
        window.present()
        clock.tick(C.FPS)

    pygame.quit()


if __name__ == "__main__":
    main()
