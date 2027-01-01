"""Place combatants on the tactical squares of a cell-based adventure map."""

from collections import deque

from model.world_map import (
    DIRECTION_OFFSETS,
    OPPOSITE_DIRECTIONS,
    TACTICAL_SQUARES_PER_CELL,
)
from rules import dice
from rules.party_rules import MAX_PARTY_SIZE


# Each 10-foot exploration cell expands into a 3×3 block of combat tiles.
MIN_ENEMY_DISTANCE = 8
MAX_ENEMY_DISTANCE = 15
ENEMY_SPAWN_ATTEMPTS = 3
FRONT_ROW_SIZE = TACTICAL_SQUARES_PER_CELL
BACK_ROW_SIZE = TACTICAL_SQUARES_PER_CELL


def tactical_square_cell(square):
    """Return the one-based world-map cell containing a zero-based tactical square."""
    x, y = square
    return x // TACTICAL_SQUARES_PER_CELL + 1, y // TACTICAL_SQUARES_PER_CELL + 1


def tactical_squares(world_map):
    """Return every playable combat square within the map's walkable cells."""
    return frozenset(
        (TACTICAL_SQUARES_PER_CELL * (cell.x - 1) + offset_x,
         TACTICAL_SQUARES_PER_CELL * (cell.y - 1) + offset_y)
        for cell in world_map.cells
        for offset_x in range(TACTICAL_SQUARES_PER_CELL)
        for offset_y in range(TACTICAL_SQUARES_PER_CELL)
    )


def _square_neighbors(world_map, square, playable_squares):
    x, y = square
    cell_position = tactical_square_cell(square)
    cell = world_map.cell_at(cell_position)
    for direction, (dx, dy) in DIRECTION_OFFSETS.items():
        neighbor = (x + dx, y + dy)
        if neighbor not in playable_squares:
            continue
        neighbor_cell_position = tactical_square_cell(neighbor)
        if neighbor_cell_position == cell_position:
            yield neighbor
            continue
        neighbor_cell = world_map.cell_at(neighbor_cell_position)
        boundary = cell.boundaries.get(direction)
        neighbor_boundary = neighbor_cell.boundaries.get(OPPOSITE_DIRECTIONS[direction])
        if (boundary is not None and boundary.is_traversable
                and neighbor_boundary is not None and neighbor_boundary.is_traversable):
            yield neighbor


def _square_adjacency(world_map, playable_squares):
    return {
        square: frozenset(_square_neighbors(world_map, square, playable_squares))
        for square in playable_squares
    }


def _formation_is_connected(positions, adjacency):
    if not positions:
        return False
    formation = set(positions)
    reached = {positions[0]}
    pending = [positions[0]]
    while pending:
        current = pending.pop()
        for neighbor in (adjacency[current] & formation) - reached:
            reached.add(neighbor)
            pending.append(neighbor)
    return reached == formation


def _party_row_offsets(member_count):
    """Return left-to-right square offsets for each occupied formation row."""
    if member_count > MAX_PARTY_SIZE:
        raise ValueError(f"a party holds at most {MAX_PARTY_SIZE} characters")
    front_count = min(member_count, FRONT_ROW_SIZE)
    back_count = min(max(member_count - FRONT_ROW_SIZE, 0), BACK_ROW_SIZE)
    rear_count = max(member_count - FRONT_ROW_SIZE - BACK_ROW_SIZE, 0)
    rows = []
    if front_count:
        start = (TACTICAL_SQUARES_PER_CELL - front_count) // 2
        rows.append(tuple(start + offset for offset in range(front_count)))
    if back_count:
        start = (TACTICAL_SQUARES_PER_CELL - back_count) // 2
        rows.append(tuple(start + offset for offset in range(back_count)))
    if rear_count == 1:
        rows.append((0,))
    elif rear_count == 2:
        rows.append((0, TACTICAL_SQUARES_PER_CELL - 1))
    return tuple(rows)


def party_spawn_positions(world_map, start_position, facing, member_count):
    """Return a 3-wide party formation, advancing it until every square fits."""
    if member_count < 0:
        raise ValueError("party member count cannot be negative")
    if member_count == 0:
        return ()
    if world_map.cell_at(start_position) is None:
        raise ValueError(f"party start position is not playable: {start_position}")
    if facing not in DIRECTION_OFFSETS:
        raise ValueError(f"invalid party facing: {facing}")

    playable_squares = tactical_squares(world_map)
    adjacency = _square_adjacency(world_map, playable_squares)
    start_cell_squares = {
        (TACTICAL_SQUARES_PER_CELL * (start_position[0] - 1) + offset_x,
         TACTICAL_SQUARES_PER_CELL * (start_position[1] - 1) + offset_y)
        for offset_x in range(TACTICAL_SQUARES_PER_CELL)
        for offset_y in range(TACTICAL_SQUARES_PER_CELL)
    }
    reachable_squares = _distance_map(adjacency, start_cell_squares)
    dx, dy = DIRECTION_OFFSETS[facing]
    forward = (dx, dy)
    right = (dy, -dx)
    cell_span = TACTICAL_SQUARES_PER_CELL - 1
    base = (
        TACTICAL_SQUARES_PER_CELL * (start_position[0] - 1),
        TACTICAL_SQUARES_PER_CELL * (start_position[1] - 1),
    )
    front = (
        base[0] + (cell_span if dx > 0 else 0),
        base[1] + (cell_span if dy > 0 else 0),
    )
    lateral_base = (
        base[0] + (cell_span if right[0] < 0 else 0),
        base[1] + (cell_span if right[1] < 0 else 0),
    )
    row_offsets = _party_row_offsets(member_count)

    min_x, max_x, min_y, max_y = world_map.bounds
    max_steps = 2 * (max_x - min_x + max_y - min_y + 2)
    for forward_steps in range(max_steps + 1):
        front_origin = (
            front[0] + forward[0] * forward_steps,
            front[1] + forward[1] * forward_steps,
        )
        positions = []
        for row_index, offsets in enumerate(row_offsets):
            row_origin = (
                front_origin[0] + lateral_base[0] - base[0] - forward[0] * row_index,
                front_origin[1] + lateral_base[1] - base[1] - forward[1] * row_index,
            )
            positions.extend(
                (row_origin[0] + right[0] * offset,
                 row_origin[1] + right[1] * offset)
                for offset in offsets
            )
        if (len(positions) == member_count
                and set(positions) <= playable_squares
                and set(positions) <= reachable_squares.keys()
                and len(set(positions)) == member_count
                and _formation_is_connected(positions, adjacency)):
            return tuple(positions)

    raise ValueError("party formation does not fit in the playable map area")


def _distance_map(adjacency, start_positions):
    distances = {}
    pending = deque()
    for position in start_positions:
        if position in adjacency and position not in distances:
            distances[position] = 0
            pending.append(position)
    while pending:
        current = pending.popleft()
        for neighbor in adjacency[current]:
            if neighbor not in distances:
                distances[neighbor] = distances[current] + 1
                pending.append(neighbor)
    return distances


def nearest_tactical_distance(world_map, start_positions, target):
    """Return the shortest playable-square distance to a target, if reachable."""
    playable_squares = tactical_squares(world_map)
    if target not in playable_squares:
        return None
    adjacency = _square_adjacency(world_map, playable_squares)
    distances = _distance_map(adjacency, start_positions)
    return distances.get(target)


def _distance_offsets(distance):
    return tuple(
        (dx, dy)
        for dx in range(-distance, distance + 1)
        for dy in range(-distance, distance + 1)
        if abs(dx) + abs(dy) == distance
    )


def enemy_spawn_positions(world_map, party_positions, enemy_count=1, roll_die=None):
    """Spawn enemies with three random attempts each and guarantee one if possible."""
    if enemy_count < 0:
        raise ValueError("enemy count cannot be negative")
    if enemy_count == 0:
        return ()
    party_positions = tuple(party_positions)
    if not party_positions:
        raise ValueError("enemy placement requires at least one party square")

    playable_squares = tactical_squares(world_map)
    if not set(party_positions) <= playable_squares:
        raise ValueError("party positions must be playable tactical squares")
    adjacency = _square_adjacency(world_map, playable_squares)
    distances = _distance_map(adjacency, party_positions)
    occupied = set(party_positions)
    spawned = []
    distance_offsets = {
        distance: _distance_offsets(distance)
        for distance in range(MIN_ENEMY_DISTANCE, MAX_ENEMY_DISTANCE + 1)
    }

    for enemy_index in range(enemy_count):
        for _ in range(ENEMY_SPAWN_ATTEMPTS):
            source = dice.choose(party_positions, roll_die)
            distance = dice.roll_between(MIN_ENEMY_DISTANCE, MAX_ENEMY_DISTANCE, roll_die)
            offset_x, offset_y = dice.choose(distance_offsets[distance], roll_die)
            candidate = (source[0] + offset_x, source[1] + offset_y)
            candidate_distance = distances.get(candidate)
            if (candidate in playable_squares and candidate not in occupied
                    and candidate_distance is not None
                    and MIN_ENEMY_DISTANCE <= candidate_distance <= MAX_ENEMY_DISTANCE):
                spawned.append(candidate)
                occupied.add(candidate)
                break

        if enemy_index == enemy_count - 1 and not spawned:
            free_squares = sorted(playable_squares - occupied)
            if not free_squares:
                raise ValueError("no playable tactical square remains for an enemy")
            eligible = [
                square for square in free_squares
                if distances.get(square) is not None
                and MIN_ENEMY_DISTANCE <= distances[square] <= MAX_ENEMY_DISTANCE
            ]
            if eligible:
                candidate_pool = eligible
            else:
                reachable = [square for square in free_squares if square in distances]
                if reachable:
                    nearest_distance = min(distances[square] for square in reachable)
                    candidate_pool = [
                        square for square in reachable
                        if distances[square] == nearest_distance
                    ]
                else:
                    nearest_distance = min(
                        min(abs(square[0] - party[0]) + abs(square[1] - party[1])
                            for party in party_positions)
                        for square in free_squares
                    )
                    candidate_pool = [
                        square for square in free_squares
                        if min(abs(square[0] - party[0]) + abs(square[1] - party[1])
                               for party in party_positions) == nearest_distance
                    ]
            candidate = dice.choose(candidate_pool, roll_die)
            spawned.append(candidate)
            occupied.add(candidate)

    return tuple(spawned)