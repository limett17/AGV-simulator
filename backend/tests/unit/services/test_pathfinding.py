from app.services.pathfinding import find_shortest_path, get_rack_access_positions


def test_finds_straight_shortest_path():
    cells = {(x, y) for x in range(5) for y in range(3)}

    path = find_shortest_path(
        passable_cells=cells,
        start=(0, 1),
        goals={(4, 1)},
    )

    assert path == [(0, 1), (1, 1), (2, 1), (3, 1), (4, 1)]


def test_routes_around_blocked_cells_without_diagonal_moves():
    cells = {(x, y) for x in range(5) for y in range(5)}
    blocked = {(2, y) for y in range(4)}

    path = find_shortest_path(
        passable_cells=cells,
        start=(0, 0),
        goals={(4, 0)},
        blocked_positions=blocked,
    )

    assert path is not None
    assert path[0] == (0, 0)
    assert path[-1] == (4, 0)
    assert not (set(path) & blocked)
    assert all(
        abs(first[0] - second[0]) + abs(first[1] - second[1]) == 1
        for first, second in zip(path, path[1:])
    )


def test_returns_none_when_goal_is_unreachable():
    cells = {(x, y) for x in range(5) for y in range(5)}
    wall = {(2, y) for y in range(5)}

    path = find_shortest_path(
        passable_cells=cells,
        start=(0, 0),
        goals={(4, 4)},
        blocked_positions=wall,
    )

    assert path is None


def test_occupied_robot_cells_are_not_used():
    cells = {(x, y) for x in range(3) for y in range(2)}
    occupied = {(1, 0)}

    path = find_shortest_path(
        passable_cells=cells,
        start=(0, 0),
        goals={(2, 0)},
        blocked_positions=occupied,
    )

    assert path == [(0, 0), (0, 1), (1, 1), (2, 1), (2, 0)]


def test_starting_cell_is_allowed_even_when_in_blocked_positions():
    cells = {(0, 0), (1, 0)}

    path = find_shortest_path(
        passable_cells=cells,
        start=(0, 0),
        goals={(1, 0)},
        blocked_positions={(0, 0)},
    )

    assert path == [(0, 0), (1, 0)]


def test_returns_single_cell_path_when_already_at_goal():
    path = find_shortest_path(
        passable_cells={(0, 0)},
        start=(0, 0),
        goals={(0, 0)},
    )

    assert path == [(0, 0)]


def test_returns_none_when_start_is_not_passable():
    path = find_shortest_path(
        passable_cells={(1, 0)},
        start=(0, 0),
        goals={(1, 0)},
    )

    assert path is None


def test_rack_access_positions_are_outside_footprint():
    positions = get_rack_access_positions(
        rack_x=2,
        rack_y=3,
        rack_width=2,
        rack_height=2,
    )

    assert positions == {
        (2, 2), (3, 2),
        (2, 5), (3, 5),
        (1, 3), (1, 4),
        (4, 3), (4, 4),
    }

