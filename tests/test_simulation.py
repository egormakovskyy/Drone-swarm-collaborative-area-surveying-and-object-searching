"""@file
@brief Проверки сенсора, движения, обмена картами и завершения миссии.
"""

import math
import random
import sys
import unittest
from unittest.mock import patch
from pathlib import Path

import pygame

# Модули симулятора импортируют друг друга относительно каталога src.
SRC_DIR = str(Path(__file__).resolve().parents[1] / "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config import CELL_SIZE, GRID_H, GRID_W
from drone import Drone
from main import _exchange_maps, _step_mission
from render import Layout, MIN_SIZE
from strategies import _move, stigmergy, zones
from ui import MissionUI
from world import World


def center(cx, cy):
    """@brief Вычисляет положение тестовой точки в центре клетки.

    @param cx Индекс столбца.
    @param cy Индекс строки.
    @return Координаты центра в единицах модели.
    """
    return (cx + 0.5) * CELL_SIZE, (cy + 0.5) * CELL_SIZE


class SimulationTests(unittest.TestCase):
    """@brief Набор изолированных проверок поведения дронов и среды."""
    def setUp(self):
        """@brief Создаёт исходную среду и дрон для очередной проверки."""
        self.world = World(seed=42)
        self.world.params["sensor"] = 2 * CELL_SIZE
        self.drone = Drone(*center(2, 3), random.Random(1))

    def test_sensor_includes_cells_on_radius_but_not_beyond(self):
        """Сенсор видит клетки только на границе радиуса обзора.

        @details Сравнивает отметки в личной и общей картах на границе обзора и за ней.
        """
        self.drone.sense(self.world)

        for grid in (self.drone.map, self.world.covered):
            self.assertTrue(grid[3][4])
            self.assertFalse(grid[4][4])

    def test_mountain_is_visible_but_hides_cell_and_target_behind_it(self):
        """Дрон видит гору, но не видит клетку и цель за ней.

        @details Проверяет карту гор, покрытие, память дрона и статус скрытой цели.
        """
        self.world.set_mountains({(3, 3)})
        self.world.toggle_target(*center(4, 3), [self.drone])

        self.drone.sense(self.world)
        self.world.check_targets([self.drone])

        self.assertIn((3, 3), self.drone.mtn_cells)
        self.assertFalse(self.drone.map[3][4])
        self.assertFalse(self.world.covered[3][4])
        self.assertFalse(self.drone.known_targets)
        self.assertFalse(self.world.targets[0]["found"])

    def test_mission_ends_only_after_last_target_is_found(self):
        """Симуляция завершается после обнаружения последней цели.

        @details Проверяет, что после первой находки поиск продолжается до второй.
        """
        drones = [self.drone]
        self.world.toggle_target(*center(4, 3), drones)
        self.world.toggle_target(*center(8, 3), drones)

        self.world.check_targets(drones)
        self.assertEqual([t["found"] for t in self.world.targets], [True, False])
        self.assertFalse(self.world.finished)

        self.drone.x, self.drone.y = center(8, 3)
        self.world.check_targets(drones)
        self.assertTrue(self.world.finished)
        self.assertEqual(self.world.finish_reason, "targets")

    def test_mission_ends_after_all_drones_fail(self):
        """Симуляция завершается после выхода из строя всех дронов.

        @details Проверяет причину all_dead при оставшейся ненайденной цели.
        """
        other = Drone(*center(6, 3), random.Random(2))
        drones = [self.drone, other]
        self.world.params["quarantine"] = 0
        self.world.params["p_fail"] = 0.01
        self.world.toggle_target(*center(30, 30), drones)
        journal = []

        with patch.object(self.world.rng_fail, "random", side_effect=[0.0, 1.0]):
            timer, links = _step_mission(
                self.world, drones, self.world.params, 0, None, journal
            )
        self.assertFalse(self.drone.alive)
        self.assertTrue(other.alive)
        self.assertFalse(self.world.finished)
        self.assertIsNone(self.world.finish_reason)

        with patch.object(self.world.rng_fail, "random", return_value=0.0):
            _step_mission(
                self.world, drones, self.world.params, timer, links, journal
            )
        self.assertFalse(other.alive)
        self.assertFalse(self.world.targets[0]["found"])
        self.assertTrue(self.world.finished)
        self.assertEqual(self.world.finish_reason, "all_dead")

    def test_middle_click_only_fails_drones_while_paused(self):
        """Нажатие колёсика на дроне или его номере вызывает отказ только на паузе.

        @details Проверяет команду отказа при выборе на карте и в списке и её отсутствие в полёте.
        """
        layout = Layout(MIN_SIZE)
        ui = MissionUI(None, None, self.world.params, layout)
        other = Drone(*center(30, 30), random.Random(2))
        drones = [self.drone, other]

        def click(pos, view=None, paused=True):
            """@brief Имитирует нажатие средней кнопки мыши.

            @param pos Позиция в пикселях.
            @param view Дрон для локального просмотра или None для общей карты.
            @param paused Признак паузы.
            @return Команда интерфейса с аргументом или None.
            """
            event = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=2, pos=pos)
            return ui.handle_event(event, paused, self.world, drones, view, [], view)

        x, y = layout.world_to_map(other.x, other.y)
        pos = layout.map.x + x, layout.map.y + y
        slot = list(ui._drone_slots(drones))[1][1].center
        self.assertEqual(click(pos), ("fail", other))
        self.assertEqual(click(slot), ("fail", other))
        self.assertIsNone(click(pos, paused=False))
        self.assertIsNone(click(slot, paused=False))
        self.assertIsNone(click(layout.map.center))
        self.assertIsNone(click(pos, self.drone))
        self.world.finished = True
        self.assertIsNone(click(pos))
        self.assertIsNone(click(slot))
        self.world.finished = False
        other.alive = False
        self.drone.x, self.drone.y = other.x + 1, other.y
        self.assertIsNone(click(pos))
        self.assertIsNone(click(slot))

    def test_surveyed_cell_stays_unavailable_after_drone_leaves(self):
        """На обследованных клетках нельзя размещать цели.

        @details После ухода дрона пробует добавить цель со смещением от центра обследованной клетки.
        """
        self.drone.sense(self.world)
        self.drone.x, self.drone.y = center(10, 3)
        self.drone.sense(self.world)

        x, y = center(4, 3)
        self.assertNotIn((4, 3), self.drone.visible_cells(self.world))
        self.assertFalse(self.world.toggle_target(x + 0.4 * CELL_SIZE, y, [self.drone]))
        self.assertEqual(self.world.targets, [])

    def test_drone_cannot_fly_over_mountain(self):
        """Дроны не могут перелетать через горы.

        @details Проверяет шаги длиной в одну и две клетки перед горой.
        """
        self.world.set_mountains({(3, 3)})
        for cells in (1, 2):
            with self.subTest(cells=cells):
                self.drone.x, self.drone.y = center(2, 3)
                self.drone.angle = 0
                dt = cells * CELL_SIZE / self.world.params["speed"]
                _move(self.drone, self.world, [self.drone], dt)
                self.assertLess(self.drone.x, 3 * CELL_SIZE)

    def test_map_exchange_at_radio_range_is_bidirectional(self):
        """При стратегии "Разделение на зоны" на границе радиуса связи дроны обмениваются картами в обе стороны.

        @details Проверяет передачу отметок покрытия, гор и координат объекта.
        """
        other = Drone(*center(6, 3), random.Random(2))
        drones = [self.drone, other]
        self.world.set_mountains({(1, 3)})
        self.world.toggle_target(*center(7, 3), drones)
        for drone in drones:
            drone.sense(self.world)

        _exchange_maps(self.world, drones, radius=3 * CELL_SIZE)
        self.assertFalse(self.drone.map[3][6])
        self.assertFalse(other.map[3][2])
        self.assertFalse(self.drone.known_targets)
        self.assertFalse(other.mtn_cells)

        _exchange_maps(self.world, drones, radius=4 * CELL_SIZE)
        self.assertTrue(self.drone.map[3][6])
        self.assertTrue(other.map[3][2])
        self.assertEqual(self.drone.known_targets, {0: center(7, 3)})
        self.assertIn((1, 3), other.mtn_cells)

    def test_mountain_blocks_map_exchange_within_radio_range(self):
        """Горы прерывают обмен картами в пределах радиуса связи.

        @details Проверяет отсутствие связи и новых отметок у получателя.
        """
        other = Drone(*center(6, 3), random.Random(2))
        self.world.set_mountains({(4, 3)})
        self.drone.sense(self.world)

        links = _exchange_maps(self.world, [self.drone, other], radius=5 * CELL_SIZE)

        self.assertFalse(links)
        self.assertFalse(other.map[3][2])

    def test_stigmergy_skips_cell_reserved_by_neighbor(self):
        """При стигмергии дрон пропускает клетку, выбранную соседом.

        @details Проверяет выбор свободной альтернативы вместо занятой клетки.
        """
        other = Drone(*center(2, 4), random.Random(2))
        other.target_cell = (3, 3)
        # Из соседних клеток не исследованы только правая и верхняя.
        for cx, cy in [(2, 3), (1, 3), (2, 4)]:
            self.drone.map[cy][cx] = True

        stigmergy(self.drone, self.world, [self.drone, other], dt=0.01)

        self.assertEqual(self.drone.target_cell, (2, 2))

    def test_zones_prioritizes_own_sector_then_searches_outside(self):
        """При стратегии «Разделение на зоны» дрон обследует свой сектор, затем переходит к поиску за его пределами.

        @details Сравнивает индекс назначения и признак поиска в секторе на обоих этапах.
        """
        # Сектор направлен вправо, а ближайшая свободная цель находится слева.
        cx, cy = GRID_W // 2, GRID_H // 2
        drone = Drone(*center(cx, cy), random.Random(3), sector_angle=0, sector_span=math.pi)
        drone.map = [[True] * GRID_W for _ in range(GRID_H)]
        drone.map[cy][cx - 1] = False
        drone.map[cy][cx + 2] = False

        zones(drone, self.world, [drone], dt=0.01)
        self.assertEqual(drone.goal, cy * GRID_W + cx + 2)
        self.assertTrue(drone.in_zone)

        drone.map[cy][cx + 2] = True
        zones(drone, self.world, [drone], dt=0.01)
        self.assertEqual(drone.goal, cy * GRID_W + cx - 1)
        self.assertFalse(drone.in_zone)
