from collections import deque
from collections.abc import Iterable

GridPosition = tuple[int, int]


def find_shortest_path(
    *,
    passable_cells: set[GridPosition],
    start: GridPosition,
    goals: Iterable[GridPosition],
    blocked_positions: set[GridPosition] | None = None,
) -> list[GridPosition] | None:
    """Return a shortest 4-directional path, including start and goal.

    All moves have equal cost, so breadth-first search finds a shortest path.
    Other robots' positions are treated as blocked cells. The starting cell is
    always allowed, even if it is also present in ``blocked_positions``.
    """
    if start not in passable_cells:
        return None

    blocked = blocked_positions or set()
    blocked = blocked - {start}
    available = passable_cells - blocked
    goal_set = set(goals) & available
    if not goal_set:
        return None
    if start in goal_set:
        return [start]

    # Stable neighbour order makes route selection deterministic in tests and
    # in the simulator: north, east, south, west.
    offsets = ((0, -1), (1, 0), (0, 1), (-1, 0))
    queue: deque[GridPosition] = deque([start])
    parents: dict[GridPosition, GridPosition | None] = {start: None}

    found_goal: GridPosition | None = None
    while queue:
        current = queue.popleft()
        for dx, dy in offsets:
            neighbour = (current[0] + dx, current[1] + dy)
            if neighbour not in available or neighbour in parents:
                continue

            parents[neighbour] = current
            if neighbour in goal_set:
                found_goal = neighbour
                queue.clear()
                break
            queue.append(neighbour)

    if found_goal is None:
        return None

    path: list[GridPosition] = []
    current: GridPosition | None = found_goal
    while current is not None:
        path.append(current)
        current = parents[current]
    path.reverse()
    return path


def get_rack_access_positions(
    *,
    rack_x: int,
    rack_y: int,
    rack_width: int,
    rack_height: int,
) -> set[GridPosition]:
    """Return cells immediately outside the rectangular rack footprint."""
    positions: set[GridPosition] = set()

    for x in range(rack_x, rack_x + rack_width):
        positions.add((x, rack_y - 1))
        positions.add((x, rack_y + rack_height))

    for y in range(rack_y, rack_y + rack_height):
        positions.add((rack_x - 1, y))
        positions.add((rack_x + rack_width, y))

    return positions
