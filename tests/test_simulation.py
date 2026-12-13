import math
import random
from unittest.mock import Mock

import pygame
import pytest

import config as C
import main
import strategies
from drone import Drone
from world import World


CELL_SIZE = C.CELL_SIZE

# Five poses (x, y, angle) per drone, captured from the loop at b22c727.
REFERENCE_POSES = {
    ("random", False): (
        ((7.8, 12.5, 0.0), (22.5, 12.8, 1.570796327)),
        ((8.1, 12.5, 0.0), (22.5, 13.1, 1.570796327)),
        ((8.4, 12.5, 0.0), (22.5, 13.4, 1.570796327)),
        ((8.7, 12.5, 0.0), (22.5, 13.7, 1.570796327)),
        ((9.0, 12.5, 0.0), (22.5, 14.0, 1.570796327)),
    ),
    ("random", True): (
        ((7.79850125, 12.529950025, 0.1), (22.470049975, 12.79850125, 1.670796327)),
        ((8.092521223, 12.589550824, 0.2), (22.410449176, 13.092521223, 1.770796327)),
        ((8.37912217, 12.678206886, 0.3), (22.321793114, 13.37912217, 1.870796327)),
        ((8.655440468, 12.795032389, 0.4), (22.204967611, 13.655440468, 1.970796327)),
        ((8.918715236, 12.938860051, 0.5), (22.061139949, 13.918715236, 2.070796327)),
    ),
    ("stigmergy", False): (
        ((7.8, 12.5, 0.0), (22.529950025, 12.79850125, 1.470796327)),
        ((8.1, 12.5, 0.0), (22.529950025, 13.09850125, 1.570796327)),
        ((8.4, 12.5, 0.0), (22.5, 13.397002499, 1.670796327)),
        ((8.7, 12.5, 0.0), (22.440399201, 13.691022473, 1.770796327)),
        ((8.99850125, 12.470049975, -0.1), (22.351743139, 13.977623419, 1.870796327)),
    ),
    ("stigmergy", True): (
        ((7.79850125, 12.529950025, 0.1), (22.5, 12.8, 1.570796327)),
        ((8.097002499, 12.55990005, 0.1), (22.440399201, 13.094019973, 1.770796327)),
        ((8.395503749, 12.589850075, 0.1), (22.323573698, 13.370338272, 1.970796327)),
        ((8.694004998, 12.6198001, 0.1), (22.154180956, 13.617938956, 2.170796327)),
        ((8.992506248, 12.649750125, 0.1), (21.938974129, 13.826950969, 2.370796327)),
    ),
    ("zones", False): (
        ((7.8, 12.5, 0.0), (22.529950025, 12.79850125, 1.470796327)),
        ((8.1, 12.5, 0.0), (22.529950025, 13.09850125, 1.570796327)),
        ((8.4, 12.5, 0.0), (22.55990005, 13.397002499, 1.470796327)),
        ((8.7, 12.5, 0.0), (22.619500849, 13.691022473, 1.370796327)),
        ((9.0, 12.5, 0.0), (22.708156911, 13.977623419, 1.270796327)),
    ),
    ("zones", True): (
        ((7.79850125, 12.529950025, 0.1), (22.5, 12.8, 1.570796327)),
        ((8.097002499, 12.55990005, 0.1), (22.440399201, 13.094019973, 1.770796327)),
        ((8.395503749, 12.589850075, 0.1), (22.380798402, 13.388039947, 1.770796327)),
        ((8.694004998, 12.6198001, 0.1), (22.321197602, 13.68205992, 1.770796327)),
        ((8.992506248, 12.649750125, 0.1), (22.261596803, 13.976079893, 1.770796327)),
    ),
}
REFERENCE_A_CELLS = frozenset((x, y) for x in range(3) for y in range(1, 4))
REFERENCE_B_CELLS = frozenset((x, y) for x in range(3, 6) for y in range(1, 4))
REFERENCE_TARGET = {"x": 30 * CELL_SIZE, "y": 30 * CELL_SIZE, "found": False}


def marked_cells(grid):
    return {(x, y) for y, row in enumerate(grid) for x, marked in enumerate(row) if marked}


def make_reference_scene(strategy, use_boids):
    params = dict(
        C.DEFAULTS,
        strategy=strategy,
        comm_interval=2 * C.DT,
        comm_radius=4 * CELL_SIZE,
        p_fail=0.0,
        use_boids=use_boids,
    )
    world = World(seed=42, params=dict(params))
    world.targets = [dict(REFERENCE_TARGET)]
    first = Drone(1.5 * CELL_SIZE, 2.5 * CELL_SIZE, random.Random(43), 0.0, math.pi)
    second = Drone(4.5 * CELL_SIZE, 2.5 * CELL_SIZE, random.Random(44), math.pi, math.pi)
    first.angle = 0.0
    second.angle = math.pi / 2
    return world, [first, second], params


def key_down(key, scancode):
    return pygame.event.Event(pygame.KEYDOWN, key=key, scancode=scancode, unicode="")


def drive_main(monkeypatch, world, drones, frames, *, params=None, observe=None):
    """Run scripted frames through the production loop with the display stubbed."""
    screen = Mock()
    screen.get_height.return_value = 720
    pending_frames = iter(frames)
    paused = True
    closing = False

    def draw_panel(panel, frame_paused, finished):
        nonlocal paused
        paused = frame_paused
        if observe is not None and not closing:
            observe(panel)

    def next_events():
        nonlocal closing
        events = next(pending_frames, None)
        if events is not None:
            return events
        if closing:
            pytest.fail("The simulation did not exit after the quit event.")
        closing = True
        events = []
        # The quit frame still reaches the update block in main().
        if not paused and not world.finished:
            events.append(key_down(pygame.K_SPACE, pygame.KSCAN_SPACE))
        events.append(pygame.event.Event(pygame.QUIT))
        return events

    with monkeypatch.context() as inputs:
        inputs.setattr(C, "DEFAULTS", world.params if params is None else params)
        inputs.setattr(main, "build_scene", lambda *_args, **_kwargs: (world, drones))
        inputs.setattr(main, "make_window", lambda: (screen, Mock(), Mock()))
        inputs.setattr(main.LeftPanel, "draw", draw_panel)
        inputs.setattr(main, "draw_world", Mock())
        inputs.setattr(main, "draw_right_panel", Mock())
        inputs.setattr(pygame.display, "set_caption", Mock())
        inputs.setattr(pygame.display, "flip", Mock())
        inputs.setattr(pygame.time, "Clock", Mock())
        inputs.setattr(pygame.mouse, "get_pos", lambda: (0, 0))
        inputs.setattr(pygame.event, "get", next_events)
        inputs.setattr(pygame, "quit", Mock())

        main.main()


def drive_steps(monkeypatch, world, drones, count=1, **options):
    space = key_down(pygame.K_SPACE, pygame.KSCAN_SPACE)
    frames = [[space]] + [[] for _ in range(count - 1)]
    drive_main(monkeypatch, world, drones, frames, **options)


@pytest.mark.parametrize(("strategy", "use_boids"), list(REFERENCE_POSES))
def test_simulation_matches_five_steps_of_original_loop(monkeypatch, strategy, use_boids):
    for _ in range(2):
        world, drones, _ = make_reference_scene(strategy, use_boids)
        trace = iter(enumerate(REFERENCE_POSES[strategy, use_boids], start=1))

        def check_frame(_panel):
            tick, poses = next(trace)
            assert world.sim_time == pytest.approx(tick * C.DT)
            assert world.finished is False
            assert world.finish_reason is None
            assert world.targets == [REFERENCE_TARGET]
            assert not world.seen_mountains

            # These cells first appear in the individual scans on step four.
            a_cells = REFERENCE_A_CELLS | ({(3, 2)} if tick >= 4 else set())
            b_cells = REFERENCE_B_CELLS | ({(4, 4)} if tick >= 4 else set())
            covered = a_cells | b_cells
            assert marked_cells(world.covered) == covered
            expected_maps = (
                (covered, covered) if strategy == "zones" and tick >= 2 else (a_cells, b_cells)
            )

            for drone, pose, expected_map in zip(drones, poses, expected_maps, strict=True):
                assert (drone.x, drone.y, drone.angle) == pytest.approx(pose, rel=0, abs=1e-8)
                assert drone.alive is True
                assert 0.0 <= drone.x <= C.WORLD_W and 0.0 <= drone.y <= C.WORLD_H
                assert marked_cells(drone.map) == expected_map
                assert not marked_cells(drone.mtn)
                assert not drone.mtn_cells
                assert drone.map_version == 0
                assert drone.known_targets == {}

        drive_steps(monkeypatch, world, drones, count=5, observe=check_frame)

        assert next(trace, None) is None


def test_main_keeps_fixed_steps_and_uses_applied_settings_across_frames(monkeypatch):
    space = key_down(pygame.K_SPACE, pygame.KSCAN_SPACE)
    slower = key_down(pygame.K_MINUS, pygame.KSCAN_MINUS)
    faster = key_down(pygame.K_EQUALS, pygame.KSCAN_EQUALS)
    draft_zones = key_down(pygame.K_3, pygame.KSCAN_3)
    frames = [
        [],  # Initially paused.
        [slower, draft_zones, space],
        [],  # The second half-speed frame produces one step.
        [space],
        [faster, faster, space],  # Double speed produces two steps.
        [],  # The first step finishes the simulation.
        [],
    ]
    world, drones, _ = make_reference_scene("random", False)
    drafts = []
    calls = []

    def make_recorder(strategy):
        def record_strategy(drone, world, drones, dt, use_boids):
            calls.append((len(drafts), dt, strategy))
            if len(calls) == 4:
                world.finished = True

        return record_strategy

    def record_draft(panel):
        drafts.append(panel.params["strategy"])

    monkeypatch.setitem(strategies.STRATEGIES, "random", make_recorder("random"))
    monkeypatch.setitem(strategies.STRATEGIES, "zones", make_recorder("zones"))

    drive_main(monkeypatch, world, drones[:1], frames, observe=record_draft)

    assert len(drafts) == len(frames)
    assert drafts[-1] == "zones"
    assert calls == [
        (2, C.DT, "random"),
        (4, C.DT, "random"),
        (4, C.DT, "random"),
        (5, C.DT, "random"),
    ]


@pytest.mark.parametrize(("strategy", "use_boids"), list(REFERENCE_POSES))
def test_step_passes_boids_flag_to_selected_strategy(monkeypatch, strategy, use_boids):
    world, drones, _ = make_reference_scene(strategy, use_boids)
    calls = []

    def record_strategy(drone, world, drones, dt, use_boids):
        calls.append((drone, dt, use_boids))

    monkeypatch.setitem(strategies.STRATEGIES, strategy, record_strategy)

    drive_steps(monkeypatch, world, drones)

    assert calls == [(drone, C.DT, use_boids) for drone in drones]


@pytest.fixture
def stationary_drones(monkeypatch):
    def stay_in_place(drone, world, drones, dt, bounce=True):
        pass

    monkeypatch.setattr(strategies, "_move", stay_in_place)


def make_exchange_scene(columns=(1, 4), *, strategy="zones", extra_mountains=()):
    params = dict(
        C.DEFAULTS,
        strategy=strategy,
        comm_interval=2 * C.DT,
        comm_radius=3 * CELL_SIZE,
        p_fail=0.0,
        sensor=CELL_SIZE,
    )
    world = World(seed=42, params=params)
    world.set_mountains([(column, 4) for column in columns] + list(extra_mountains))
    drones = []
    for index, column in enumerate(columns):
        x = (column + 0.5) * CELL_SIZE
        drone = Drone(x, 2.5 * CELL_SIZE, random.Random(43 + index))
        world.targets.append({"x": x, "y": 0.5 * CELL_SIZE, "found": False})
        drone.map[0][column] = True
        drone.merge_mountains({(column, 4)})
        drone.merge_targets({index: (x, 0.5 * CELL_SIZE)})
        drones.append(drone)
    return world, drones


def assert_received(drone, index, column, expected):
    assert drone.map[0][column] is expected
    assert drone.mtn[4][column] is expected
    assert ((column, 4) in drone.mtn_cells) is expected
    assert (index in drone.known_targets) is expected
    if expected:
        assert drone.known_targets[index] == ((column + 0.5) * CELL_SIZE, 0.5 * CELL_SIZE)


def assert_pair_exchange(drones, expected):
    assert_received(drones[0], 1, 4, expected)
    assert_received(drones[1], 0, 1, expected)


def check_exchange_over_steps(monkeypatch, world, drones, expected_by_step):
    expected = iter(expected_by_step)

    def check_frame(_panel):
        assert_pair_exchange(drones, next(expected))

    drive_steps(monkeypatch, world, drones, len(expected_by_step), observe=check_frame)
    assert next(expected, None) is None


@pytest.mark.usefixtures("stationary_drones")
def test_zones_merge_at_inclusive_timer_and_distance_thresholds(monkeypatch):
    world, drones = make_exchange_scene()

    check_exchange_over_steps(monkeypatch, world, drones, [False, True])


@pytest.mark.usefixtures("stationary_drones")
@pytest.mark.parametrize("barrier", ["out_of_range", "mountain", "inactive"])
def test_zones_skip_ineligible_pairs_but_reset_timer(monkeypatch, barrier):
    mountains = [(3, 2)] if barrier == "mountain" else []
    world, drones = make_exchange_scene(extra_mountains=mountains)
    if barrier == "out_of_range":
        drones[1].x += CELL_SIZE / 8
    elif barrier == "inactive":
        drones[1].alive = False

    tick = 0

    def check_frame(_panel):
        nonlocal tick
        tick += 1
        assert_pair_exchange(drones, tick == 4)
        if tick == 2:
            if barrier == "out_of_range":
                drones[1].x = 4.5 * CELL_SIZE
            elif barrier == "mountain":
                assert world.set_cell(3, 2, False, drones)
            else:
                drones[1].alive = True

    drive_steps(monkeypatch, world, drones, count=4, observe=check_frame)

    assert tick == 4


@pytest.mark.usefixtures("stationary_drones")
def test_zones_merge_in_pair_order_and_discard_excess_elapsed_time(monkeypatch):
    world, drones = make_exchange_scene((1, 4, 7))
    first, middle, last = drones
    world.params["comm_interval"] = 1.25 * C.DT
    tick = 0

    def check_frame(_panel):
        nonlocal tick
        tick += 1
        assert_received(last, 0, 1, tick >= 2)
        assert_received(middle, 2, 7, tick >= 2)
        assert_received(first, 2, 7, tick == 4)

    drive_steps(monkeypatch, world, drones, count=4, observe=check_frame)

    assert tick == 4


@pytest.mark.usefixtures("stationary_drones")
@pytest.mark.parametrize("strategy", ["random", "stigmergy"])
def test_other_strategies_do_not_exchange_when_interval_elapses(monkeypatch, strategy):
    world, drones = make_exchange_scene(strategy=strategy)

    check_exchange_over_steps(monkeypatch, world, drones, [False, False])


def mock_failure_draws(monkeypatch, world, values, events):
    draws = iter(values)

    def draw():
        value = next(draws)
        events.append(("rng", value))
        return value

    monkeypatch.setattr(world.rng_fail, "random", draw)


@pytest.mark.parametrize("sensor, found", [(CELL_SIZE, True), (CELL_SIZE / 4, False)])
def test_main_uses_applied_step_settings_and_world_sensor(monkeypatch, sensor, found):
    dt = C.DT / 2
    monkeypatch.setattr(C, "DT", dt)
    world, drones = make_exchange_scene(strategy="random")
    world.params.update(
        quarantine=2 * dt,
        comm_interval=3 * dt,
        comm_radius=CELL_SIZE,
        p_fail=C.DEFAULTS["p_fail"],
        sensor=sensor,
    )
    params = dict(
        world.params,
        strategy="zones",
        use_boids=True,
        quarantine=0.0,
        p_fail=0.0,
        comm_interval=2 * dt,
        comm_radius=3 * CELL_SIZE,
        sensor=CELL_SIZE / 4,
    )
    nearby = {"x": 2.5 * CELL_SIZE, "y": 2.5 * CELL_SIZE, "found": False}
    world.targets.append(nearby)
    events = []
    mock_failure_draws(monkeypatch, world, [0.0] * 4, events)

    def record_zones(drone, world, drones, dt, use_boids):
        events.append(("zones", drone.id, dt, use_boids))

    monkeypatch.setitem(strategies.STRATEGIES, "zones", record_zones)
    expected_events = [("rng", 0.0), ("rng", 0.0)]
    expected_events.extend(("zones", drone.id, dt, True) for drone in drones)
    tick = 0

    def check_frame(_panel):
        nonlocal tick
        tick += 1
        assert events == expected_events
        events.clear()
        assert world.sim_time == pytest.approx(tick * dt)
        assert all(drone.alive for drone in drones)
        assert_pair_exchange(drones, tick == 2)

        first = drones[0]
        assert nearby["found"] is found
        assert first.map[2][2] is found
        assert (2 in first.known_targets) is found

    drive_steps(monkeypatch, world, drones, count=2, params=params, observe=check_frame)

    assert tick == 2


def test_inactive_observer_cannot_find_visible_target(monkeypatch):
    world = World(seed=42, params=dict(C.DEFAULTS, sensor=4 * CELL_SIZE))
    world.targets = [{"x": 3.75 * CELL_SIZE, "y": 2.5 * CELL_SIZE, "found": False}]
    drone = Drone(1.5 * CELL_SIZE, 2.5 * CELL_SIZE, random.Random(43))
    drone.alive = False

    drive_steps(monkeypatch, world, [drone])

    assert world.targets[0]["found"] is False
    assert drone.known_targets == {}
    assert not marked_cells(drone.map)
    assert not marked_cells(world.covered)


def test_target_is_found_on_the_step_that_enters_sensor_range(monkeypatch):
    world = World(seed=42, params=dict(C.DEFAULTS, sensor=CELL_SIZE))
    y = 2.5 * CELL_SIZE
    target = {"x": 3.5 * CELL_SIZE, "y": y, "found": False}
    world.targets = [target]
    half_move = world.params["speed"] * C.DT / 2
    drone = Drone(2 * CELL_SIZE - half_move, y, random.Random(43))
    drone.angle = 0.0
    monkeypatch.setattr(drone.rng, "random", lambda: 0.5)

    drive_steps(monkeypatch, world, [drone])

    assert drone.x == pytest.approx(2 * CELL_SIZE + half_move)
    assert target["found"] is True
    assert world.finished is True
    assert world.finish_reason == "targets"


def test_quarantine_and_failure_checks_precede_per_drone_strategy_and_sensing(monkeypatch):
    world = World(seed=42, params=dict(C.DEFAULTS, quarantine=2 * C.DT))
    first = Drone(1.5 * CELL_SIZE, 2.5 * CELL_SIZE, random.Random(43))
    second = Drone(4.5 * CELL_SIZE, 2.5 * CELL_SIZE, random.Random(44))
    drones = [first, second]
    events = []
    threshold = world.params["p_fail"] * C.DT
    mock_failure_draws(monkeypatch, world, [threshold, 0.0, 0.0], events)
    original_sense = Drone.sense

    def record_strategy(drone, world, drones, dt, use_boids):
        events.append(("strategy", drone.id))
        strategies.random_walk(drone, world, drones, dt, use_boids)

    def record_sense(drone, world):
        events.append(("sense", drone.id))
        original_sense(drone, world)

    monkeypatch.setitem(strategies.STRATEGIES, "random", record_strategy)
    monkeypatch.setattr(Drone, "sense", record_sense)

    actions_for_both = [
        ("strategy", first.id), ("sense", first.id),
        ("strategy", second.id), ("sense", second.id),
    ]
    journals = [
        actions_for_both,
        actions_for_both,
        [("rng", threshold), ("rng", 0.0), ("strategy", first.id), ("sense", first.id)],
        [("rng", 0.0)],
    ]
    tick = 0

    def check_frame(_panel):
        nonlocal tick
        assert events == journals[tick]
        events.clear()
        tick += 1
        assert first.alive is (tick < 4)
        assert second.alive is (tick < 3)
        assert world.finished is (tick == 4)

    drive_steps(monkeypatch, world, drones, count=4, observe=check_frame)

    assert tick == 4
    assert world.finish_reason == "all_dead"


@pytest.mark.parametrize(
    "time_multiplier, p_fail",
    [(1.0, 0.0), (0.5, C.DEFAULTS["p_fail"])],
    ids=["zero-probability", "strict-half-step-threshold"],
)
def test_step_consumes_failure_draw_and_preserves_agent_at_threshold(
    monkeypatch, time_multiplier, p_fail
):
    dt = C.DT * time_multiplier
    monkeypatch.setattr(C, "DT", dt)
    world = World(seed=42, params=dict(C.DEFAULTS, quarantine=0.0, p_fail=p_fail))
    drone = Drone(1.5 * CELL_SIZE, 2.5 * CELL_SIZE, random.Random(43))
    events = []
    mock_failure_draws(monkeypatch, world, [p_fail * dt], events)

    drive_steps(monkeypatch, world, [drone])

    assert events == [("rng", p_fail * dt)]
    assert drone.alive is True
    assert world.finished is False


def test_all_dead_takes_precedence_over_already_found_targets(monkeypatch):
    world = World(seed=42, params=dict(C.DEFAULTS, quarantine=0.0))
    world.targets = [{"x": 3.75 * CELL_SIZE, "y": 2.5 * CELL_SIZE, "found": True}]
    drone = Drone(1.5 * CELL_SIZE, 2.5 * CELL_SIZE, random.Random(43))
    mock_failure_draws(monkeypatch, world, [0.0], [])

    drive_steps(monkeypatch, world, [drone])

    assert drone.alive is False
    assert world.finished is True
    assert world.finish_reason == "all_dead"
