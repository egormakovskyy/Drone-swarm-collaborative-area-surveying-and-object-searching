import math
import random

import pytest

import config as C
from drone import Drone
from strategies import _move, stigmergy, zones
from world import World


CELL_SIZE = C.CELL_SIZE


@pytest.fixture
def world():
    return World(seed=42, mountain_seed=42)


def make_drone(x, y):
    return Drone(x, y, random.Random(43))


def test_leaving_world_clamps_position_and_reflects_heading(world):
    distance = world.params["speed"] * C.DT
    y = 1.5 * CELL_SIZE
    drone = make_drone(distance / 2, y)
    drone.angle = math.pi

    _move(drone, world, [drone], C.DT)

    assert (drone.x, drone.y) == pytest.approx((0.0, y))
    assert drone.angle == pytest.approx(0.0)


def test_moving_straight_into_mountain_reflects_in_place(world):
    world.set_mountains([(2, 2)])
    distance = world.params["speed"] * C.DT
    start = (2 * CELL_SIZE - distance / 2, 2.5 * CELL_SIZE)
    drone = make_drone(*start)
    drone.angle = 0.0

    _move(drone, world, [drone], C.DT)

    assert (drone.x, drone.y) == pytest.approx(start)
    assert drone.angle == pytest.approx(math.pi)


@pytest.mark.parametrize("bounce, expected_angle", [(True, 3 * math.pi / 4), (False, math.pi / 4)])
def test_mountain_collision_slides_along_clear_axis(world, bounce, expected_angle):
    world.set_mountains([(2, 2)])
    delta = world.params["speed"] * C.DT / math.sqrt(2)
    x, y = 2 * CELL_SIZE - delta / 2, 2.5 * CELL_SIZE
    drone = make_drone(x, y)
    drone.angle = math.pi / 4

    _move(drone, world, [drone], C.DT, bounce=bounce)

    assert (drone.x, drone.y) == pytest.approx((x, y + delta))
    assert drone.angle == pytest.approx(expected_angle)


def test_mountain_collision_with_both_axes_blocked_reverses_heading(world):
    world.set_mountains([(2, 1), (1, 2), (2, 2)])
    delta = world.params["speed"] * C.DT / math.sqrt(2)
    start = (2 * CELL_SIZE - delta / 2, 2 * CELL_SIZE - delta / 2)
    drone = make_drone(*start)
    drone.angle = math.pi / 4

    _move(drone, world, [drone], C.DT)

    assert (drone.x, drone.y) == pytest.approx(start)
    assert drone.angle == pytest.approx(5 * math.pi / 4)


@pytest.mark.parametrize(
    "radius, found, cell_seen, position_known",
    [
        (1.375, False, False, False),
        (1.5, True, False, False),
        (1.875, True, False, False),
        (2.0, True, True, False),
        (2.125, True, True, False),
        (2.25, True, True, True),
    ],
)
def test_sensor_uses_separate_distance_thresholds(world, radius, found, cell_seen, position_known):
    world.params["sensor"] = radius * CELL_SIZE
    target = {"x": 3.75 * CELL_SIZE, "y": 2.5 * CELL_SIZE, "found": False}
    world.targets = [target]
    drone = make_drone(1.5 * CELL_SIZE, 2.5 * CELL_SIZE)

    drone.sense(world)
    world.check_targets([drone])

    assert target["found"] is found
    assert drone.map[2][3] is cell_seen
    expected_targets = {0: (target["x"], target["y"])} if position_known else {}
    assert drone.known_targets == expected_targets
    assert world.finished is found
    assert world.finish_reason == ("targets" if found else None)


@pytest.mark.parametrize("target_x, target_visible", [(3.75, True), (4.75, False)])
def test_sensor_sees_mountain_face_but_not_cells_behind_it(world, target_x, target_visible):
    world.params["sensor"] = 4 * CELL_SIZE
    world.set_mountains([(3, 2)])
    target = {"x": target_x * CELL_SIZE, "y": 2.5 * CELL_SIZE, "found": False}
    world.targets = [target]
    drone = make_drone(1.5 * CELL_SIZE, 2.5 * CELL_SIZE)

    drone.sense(world)
    world.check_targets([drone])

    assert drone.map[2][3] and drone.mtn[2][3]
    assert not drone.map[2][4]
    assert (0 in drone.known_targets) is target_visible
    assert target["found"] is target_visible


def test_map_merges_keep_original_data_and_only_new_mountains_bump_version():
    receiver = make_drone(10.0, 10.0)
    sender = make_drone(20.0, 20.0)
    receiver.map[0][1] = True
    sender.map[0][2] = True
    receiver.merge_mountains({(1, 1)})
    sender.merge_mountains({(2, 2), (3, 3)})
    receiver.known_targets = {0: (10.0, 11.0)}
    sender.known_targets = {1: (20.0, 21.0)}
    version = receiver.map_version

    receiver.merge_map(sender.map)
    receiver.merge_targets(sender.known_targets)

    assert receiver.map[0][1] and receiver.map[0][2]
    assert receiver.known_targets == {0: (10.0, 11.0), 1: (20.0, 21.0)}
    assert receiver.map_version == version

    receiver.merge_mountains(sender.mtn_cells)

    assert receiver.mtn_cells == {(1, 1), (2, 2), (3, 3)}
    assert receiver.mtn[2][2] and receiver.mtn[3][3]
    assert receiver.map_version == version + 1

    receiver.merge_mountains(sender.mtn_cells)

    assert receiver.map_version == version + 1


@pytest.mark.parametrize("cell_claimed, expected_cell", [(False, (3, 2)), (True, (4, 2))])
def test_stigmergy_skips_cell_claimed_by_visible_neighbor(world, cell_claimed, expected_cell):
    drone = make_drone(2.5 * CELL_SIZE, 2.5 * CELL_SIZE)
    drone.map = [[True] * C.GRID_W for _ in range(C.GRID_H)]
    drone.map[2][3] = drone.map[2][4] = False
    drones = [drone]
    if cell_claimed:
        neighbor = make_drone(2.5 * CELL_SIZE, 3.5 * CELL_SIZE)
        neighbor.target_cell = (3, 2)
        drones.append(neighbor)

    stigmergy(drone, world, drones, C.DT)

    assert drone.target_cell == expected_cell


@pytest.mark.parametrize("sector_explored, expected_x", [(False, 22), (True, 19)])
def test_zones_prefers_its_sector_until_explored(world, sector_explored, expected_x):
    drone = Drone(C.WORLD_W / 2, C.WORLD_H / 2, random.Random(43), 0.0, math.pi / 2)
    drone.map = [[True] * C.GRID_W for _ in range(C.GRID_H)]
    drone.map[20][19] = False
    drone.map[20][22] = sector_explored

    zones(drone, world, [drone], C.DT)

    assert drone.goal == 20 * C.GRID_W + expected_x
    assert drone.in_zone is not sector_explored
