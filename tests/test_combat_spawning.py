import pytest

from model.world_map import Boundary, MapCell, WorldMap
from rules import adventure
from rules.combat_spawning import (
    MAX_ENEMY_DISTANCE,
    MIN_ENEMY_DISTANCE,
    TACTICAL_SQUARES_PER_CELL,
    _distance_offsets,
    enemy_spawn_positions,
    nearest_tactical_distance,
    party_spawn_positions,
    tactical_square_cell,
    tactical_squares,
)


class ScriptedRolls:
    """Script spawn attempts: first party square, minimum distance, a fixed offset."""

    def __init__(self, offset, distance=MIN_ENEMY_DISTANCE):
        offset_roll = _distance_offsets(distance).index(offset) + 1
        self.attempt = (1, 1, offset_roll)  # source, distance, offset
        self.calls = 0

    @property
    def attempts(self):
        return self.calls // 3

    def __call__(self, low, high):
        self.calls += 1
        if self.calls > 9:  # Fallback choice after three failed attempts.
            return 1
        return self.attempt[(self.calls - 1) % 3]


def test_one_cell_corridor_is_three_combat_squares_wide():
    corridor_row = [
        square for square in tactical_squares(adventure.FIRST_ROOM_MAP)
        if tactical_square_cell(square) == (2, 1)
    ]
    assert TACTICAL_SQUARES_PER_CELL == 3
    assert len({square[0] for square in corridor_row}) == 3
    assert len(corridor_row) == 9


@pytest.mark.parametrize(("facing", "expected"), [
    ("north", ((3, 11), (4, 11), (5, 11), (4, 10))),
    ("east", ((5, 11), (5, 10), (5, 9), (4, 10))),
    ("south", ((5, 9), (4, 9), (3, 9), (4, 10))),
    ("west", ((3, 9), (3, 10), (3, 11), (4, 10))),
])
def test_party_formation_puts_the_first_three_in_front(facing, expected):
    positions = party_spawn_positions(adventure.FIRST_ROOM_MAP, (2, 4), facing, 4)

    assert positions == expected
    assert len(set(positions)) == 4
    assert set(positions) <= tactical_squares(adventure.FIRST_ROOM_MAP)


def test_wide_party_stands_three_abreast_in_a_one_cell_corridor():
    positions = party_spawn_positions(adventure.FIRST_ROOM_MAP, (2, 3), "north", 6)

    assert positions == (
        (3, 8), (4, 8), (5, 8),
        (3, 7), (4, 7), (5, 7),
    )
    assert set(positions) <= tactical_squares(adventure.FIRST_ROOM_MAP)


def test_seventh_party_member_stands_on_the_rear_left_flank():
    positions = party_spawn_positions(adventure.FIRST_ROOM_MAP, (2, 3), "north", 7)

    assert positions[-1] == (3, 6)
    assert (4, 6) not in positions


def test_full_party_fills_the_rear_flanks_of_a_cell():
    positions = party_spawn_positions(adventure.FIRST_ROOM_MAP, (2, 3), "north", 8)

    assert positions == (
        (3, 8), (4, 8), (5, 8),
        (3, 7), (4, 7), (5, 7),
        (3, 6), (5, 6),
    )
    assert set(positions) <= tactical_squares(adventure.FIRST_ROOM_MAP)


def test_party_of_eight_fits_in_one_cell():
    walls = {direction: Boundary("wall") for direction in ("north", "east", "south", "west")}
    tiny_map = WorldMap(
        id="tiny", name="Tiny", cell_size_feet=10, start_position=(1, 1),
        start_facing="north",
        cells=(MapCell(1, 1, 1, "A tiny room", walls),),
    )
    positions = party_spawn_positions(tiny_map, (1, 1), "east", 8)

    assert positions == (
        (2, 2), (2, 1), (2, 0),
        (1, 2), (1, 1), (1, 0),
        (0, 2), (0, 0),
    )
    with pytest.raises(ValueError, match="at most 8"):
        party_spawn_positions(tiny_map, (1, 1), "east", 9)


def test_enemy_spawns_on_a_playable_square_within_spawn_distance():
    party = party_spawn_positions(adventure.FIRST_ROOM_MAP, (2, 1), "north", 4)
    rolls = ScriptedRolls((0, MIN_ENEMY_DISTANCE))

    spawned = enemy_spawn_positions(adventure.FIRST_ROOM_MAP, party, 1, roll_die=rolls)

    assert spawned == ((3, 10),)
    assert spawned[0] in tactical_squares(adventure.FIRST_ROOM_MAP)
    assert MIN_ENEMY_DISTANCE <= nearest_tactical_distance(
        adventure.FIRST_ROOM_MAP, party, spawned[0]
    ) <= MAX_ENEMY_DISTANCE
    assert rolls.attempts == 1


def test_last_enemy_is_guaranteed_after_three_off_map_attempts():
    party = party_spawn_positions(adventure.FIRST_ROOM_MAP, (2, 1), "north", 4)
    rolls = ScriptedRolls((-MIN_ENEMY_DISTANCE, 0))

    spawned = enemy_spawn_positions(adventure.FIRST_ROOM_MAP, party, 1, roll_die=rolls)

    assert len(spawned) == 1
    assert spawned[0] in tactical_squares(adventure.FIRST_ROOM_MAP)
    assert MIN_ENEMY_DISTANCE <= nearest_tactical_distance(
        adventure.FIRST_ROOM_MAP, party, spawned[0]
    ) <= MAX_ENEMY_DISTANCE
    assert rolls.attempts == 3


def test_enemy_uses_nearest_free_square_when_map_is_too_small_for_distance():
    walls = {direction: Boundary("wall") for direction in ("north", "east", "south", "west")}
    tiny_map = WorldMap(
        id="tiny", name="Tiny", cell_size_feet=10, start_position=(1, 1),
        start_facing="north",
        cells=(MapCell(1, 1, 1, "A tiny room", walls),),
    )
    party = ((0, 0),)

    spawned = enemy_spawn_positions(
        tiny_map, party, 1, roll_die=ScriptedRolls((-MIN_ENEMY_DISTANCE, 0))
    )

    assert len(spawned) == 1
    assert spawned[0] in tactical_squares(tiny_map)
    assert spawned[0] != party[0]
    assert nearest_tactical_distance(tiny_map, party, spawned[0]) == 1