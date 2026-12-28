import pytest

from model.world_map import Boundary, MapCell, WorldMap
from rules import adventure
from rules.combat_spawning import (
    enemy_spawn_positions,
    nearest_tactical_distance,
    party_spawn_positions,
    tactical_squares,
)


class ScriptedRandom:
    def __init__(self, offset):
        self.offset = offset
        self.distance = 5
        self.randint_calls = 0

    def choice(self, values):
        values = tuple(values)
        if values and all(abs(x) + abs(y) == self.distance for x, y in values):
            return self.offset
        return values[0]

    def randint(self, lower, upper):
        self.randint_calls += 1
        return self.distance


@pytest.mark.parametrize(("facing", "expected"), [
    ("north", ((2, 7), (3, 7), (2, 6), (3, 6))),
    ("east", ((3, 7), (3, 6), (2, 7), (2, 6))),
    ("south", ((3, 6), (2, 6), (3, 7), (2, 7))),
    ("west", ((2, 6), (2, 7), (3, 6), (3, 7))),
])
def test_party_formation_uses_two_rows_facing_the_encounter(facing, expected):
    positions = party_spawn_positions(adventure.FIRST_ROOM_MAP, (2, 4), facing, 4)

    assert positions == expected
    assert len(set(positions)) == 4
    assert set(positions) <= tactical_squares(adventure.FIRST_ROOM_MAP)


def test_wide_party_moves_forward_until_its_rows_fit_the_room():
    positions = party_spawn_positions(adventure.FIRST_ROOM_MAP, (2, 3), "north", 6)

    assert positions == (
        (1, 7), (2, 7), (3, 7),
        (1, 6), (2, 6), (3, 6),
    )
    assert set(positions) <= tactical_squares(adventure.FIRST_ROOM_MAP)


def test_party_formation_does_not_cross_a_wall_to_fit():
    with pytest.raises(ValueError, match="party formation"):
        party_spawn_positions(adventure.FIRST_ROOM_MAP, (2, 1), "east", 8)


def test_enemy_spawns_on_a_playable_square_five_to_ten_steps_away():
    party = party_spawn_positions(adventure.FIRST_ROOM_MAP, (2, 1), "north", 4)
    rng = ScriptedRandom((0, 5))

    spawned = enemy_spawn_positions(adventure.FIRST_ROOM_MAP, party, 1, rng=rng)

    assert spawned == ((2, 6),)
    assert spawned[0] in tactical_squares(adventure.FIRST_ROOM_MAP)
    assert 5 <= nearest_tactical_distance(
        adventure.FIRST_ROOM_MAP, party, spawned[0]
    ) <= 10
    assert rng.randint_calls == 1


def test_last_enemy_is_guaranteed_after_three_off_map_attempts():
    party = party_spawn_positions(adventure.FIRST_ROOM_MAP, (2, 1), "north", 4)
    rng = ScriptedRandom((-5, 0))

    spawned = enemy_spawn_positions(adventure.FIRST_ROOM_MAP, party, 1, rng=rng)

    assert len(spawned) == 1
    assert spawned[0] in tactical_squares(adventure.FIRST_ROOM_MAP)
    assert 5 <= nearest_tactical_distance(
        adventure.FIRST_ROOM_MAP, party, spawned[0]
    ) <= 10
    assert rng.randint_calls == 3


def test_enemy_uses_nearest_free_square_when_map_is_too_small_for_distance():
    walls = {direction: Boundary("wall") for direction in ("north", "east", "south", "west")}
    tiny_map = WorldMap(
        id="tiny", name="Tiny", cell_size_feet=10, start_position=(1, 1),
        start_facing="north",
        cells=(MapCell(1, 1, 1, "A tiny room", walls),),
    )
    party = ((0, 0),)

    spawned = enemy_spawn_positions(
        tiny_map, party, 1, rng=ScriptedRandom((-5, 0))
    )

    assert len(spawned) == 1
    assert spawned[0] in tactical_squares(tiny_map)
    assert spawned[0] != party[0]
    assert nearest_tactical_distance(tiny_map, party, spawned[0]) == 1