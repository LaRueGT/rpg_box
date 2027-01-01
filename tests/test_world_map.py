import json

import pytest

from model.game_session import GameSession
from model.character import Character
from model.item import Item, ItemType
from model.party import Party
from model.world_map import DIRECTION_OFFSETS, FIRST_ROOM_MAP_PATH, load_world_map
from client_support import enter_first_room
from rules import adventure, encounter_rules
from rules.commerce import buy, sell


def _write_map(tmp_path, update=None):
    raw_map = json.loads(FIRST_ROOM_MAP_PATH.read_text(encoding="utf-8"))
    if update is not None:
        update(raw_map)
    path = tmp_path / "map.json"
    path.write_text(json.dumps(raw_map), encoding="utf-8")
    return load_world_map(path)


def test_first_room_map_defines_cells_boundaries_and_reserved_encounter():
    world_map = load_world_map()

    assert world_map.id == adventure.FIRST_ROOM_ID
    assert world_map.cell_size_feet == 10
    assert world_map.start_position == adventure.FIRST_ROOM_START == (2, 1)
    assert world_map.start_facing == "north"
    assert world_map.bounds == (1, 3, 1, 18)
    assert len({cell.id for cell in world_map.cells}) == 36
    assert len({cell.position for cell in world_map.cells}) == 36
    assert all(
        set(cell.boundaries) == set(DIRECTION_OFFSETS) for cell in world_map.cells
    )
    assert world_map.cell_at((3, 6)).encounter_id is None
    assert world_map.cell_at((3, 6)).event_ids == ()
    chest = world_map.cell_at((3, 6)).objects[0]
    assert chest.model == "treasure_chest.egg"
    assert (chest.x, chest.y) == (2, 2)
    assert world_map.cell_at((2, 1)).objects == ()
    assert world_map.boundary_at((2, 1), "south").target_area_id == "dungeon_entrance"


def test_first_room_path_layout():
    world_map = load_world_map()
    positions = (
        {(2, y) for y in range(1, 10)}
        | {(x, y) for x in range(1, 4) for y in range(4, 7)}
        | {(x, y) for x in range(1, 4) for y in range(10, 13)}
        | {(2, y) for y in range(13, 16)}
        | {(x, y) for x in range(1, 4) for y in range(16, 19)}
    )
    assert {cell.position for cell in world_map.cells} == positions
    for cell in world_map.cells:
        for direction, (dx, dy) in DIRECTION_OFFSETS.items():
            neighbor = (cell.x + dx, cell.y + dy)
            if neighbor in positions:
                assert cell.boundaries[direction].is_traversable
            elif (cell.position, direction) != ((2, 1), "south"):
                assert cell.boundaries[direction].kind == "wall"
    assert world_map.cell_at((2, 3)).encounter_id == "test_guard"
    assert world_map.cell_at((2, 9)).encounter_id == "rocks_fall"
    assert all(world_map.cell_at((2, y)).encounter_id is None for y in (13, 14, 15))
    room_encounters = {
        world_map.cell_at(position).encounter_id
        for position in (
            (2, 16),
            (1, 16),
            (3, 16),
            (1, 17),
            (3, 17),
            (1, 18),
            (2, 18),
            (3, 18),
        )
    }
    assert room_encounters == {
        "test_coinflip",
        "test_d4",
        "test_d6",
        "test_d8",
        "test_d10",
        "test_d12",
        "test_d20",
        "test_percentile",
    }
    assert all(
        world_map.cell_at(position).description
        for position in (
            (2, 16),
            (1, 16),
            (3, 16),
            (1, 17),
            (3, 17),
            (1, 18),
            (2, 18),
            (3, 18),
        )
    )
    assert world_map.cell_at((2, 17)).encounter_id is None
    stall = world_map.cell_at((3, 12))
    assert stall.encounter_id == "market_shop"
    assert stall.objects[0].model == "market_stall.egg"
    assert (stall.objects[0].x, stall.objects[0].y) == (2, 2)
    bed = world_map.cell_at((1, 10)).objects[0]
    assert (bed.x, bed.y) == (0, 0)


def test_map_supports_irregular_walkable_shapes(tmp_path):
    def remove_north_east_cell(raw_map):
        raw_map["cells"] = [
            cell for cell in raw_map["cells"] if (cell["x"], cell["y"]) != (3, 6)
        ]
        next(cell for cell in raw_map["cells"] if (cell["x"], cell["y"]) == (2, 6))[
            "boundaries"
        ]["east"] = {"type": "wall"}
        next(cell for cell in raw_map["cells"] if (cell["x"], cell["y"]) == (3, 5))[
            "boundaries"
        ]["north"] = {"type": "wall"}

    world_map = _write_map(tmp_path, remove_north_east_cell)

    assert len(world_map.cells) == 35
    assert world_map.cell_at((3, 6)) is None
    assert world_map.cell_at((2, 6)) is not None


def test_market_room_shop_is_reachable_and_trades_all_item_types():
    party = Party()
    hero = Character()
    hero.strength = 18
    hero.gold = 20
    party.add_member(hero)
    session = GameSession(party)
    session.area_id = adventure.FIRST_ROOM_ID
    session.position = (2, 9)
    session.facing = "north"
    for _ in range(3):
        assert adventure.move_forward(session).moved
    session.facing = "east"
    assert adventure.move_forward(session).encounter_id == "market_shop"
    assert encounter_rules.resolve_encounter(session, "trade")
    shop = session.shop_states[session.pending_shop]
    assert buy(shop, hero, 0).name == "Food rations"
    for item_type in ItemType:
        item = Item(f"Goods {item_type.value}", 1, 1, item_type)
        hero.inventory.add(item)
        assert sell(shop, hero, item) == 1
    session.pending_shop = None
    session.facing = "west"
    assert adventure.move_forward(session).moved
    session.facing = "east"
    assert adventure.move_forward(session).encounter_id == "market_shop"
    assert encounter_rules.resolve_encounter(session, "trade")
    assert session.shop_states[session.pending_shop] is shop


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda data: data["cells"][1].update(id=1), "duplicate cell id"),
        (lambda data: data["cells"][1].update(x=2, y=1), "duplicate cell coordinates"),
        (lambda data: data["cells"][0].update(x=0), "one-based positive integers"),
        (lambda data: data["cells"][0]["boundaries"].pop("north"), "must define north"),
        (
            lambda data: data["cells"][1]["boundaries"].update(south={"type": "wall"}),
            "does not match",
        ),
        (
            lambda data: data["cells"][0]["boundaries"].update(west={"type": "open"}),
            "opens into a missing cell",
        ),
        (lambda data: data["start"].update(x=9), "start position is not a cell"),
        (
            lambda data: data["cells"][0]["boundaries"]["south"].pop("target_area_id"),
            "needs target_area_id",
        ),
        (lambda data: data.update(cell_size_feet=5), "must be 10"),
        (lambda data: data["cells"][0].update(objects={}), "objects must be a list"),
        (
            lambda data: data["cells"][0].update(safe_rest="yes"),
            "safe_rest must be boolean",
        ),
        (
            lambda data: data["cells"][0].update(objects=[{}]),
            "id must be a non-empty string",
        ),
        (
            lambda data: data["cells"][0].update(
                objects=[{"id": "x", "model": "../x.egg"}]
            ),
            "model must be an .egg filename",
        ),
        (
            lambda data: data["cells"][0].update(
                objects=[{"id": "x", "model": "x.egg", "x": 3, "y": 1}]
            ),
            "3×3 grid",
        ),
    ],
)
def test_invalid_map_definitions_are_rejected(tmp_path, change, message):
    with pytest.raises(ValueError, match=message):
        _write_map(tmp_path, change)


def test_adventure_movement_uses_map_edges_and_searches_chest():
    session = enter_first_room(GameSession(Party()))

    movement = adventure.move_forward(session)
    assert movement.moved
    assert movement.encounter_id is None
    movement = adventure.move_forward(session)
    assert movement.moved
    assert movement.encounter_id == "test_guard"
    assert session.position == (2, 3)
    assert "hallway" in adventure.scene_for_session(session)["pages"][0]["text"]
    assert encounter_rules.resolve_encounter(session, "resolve")

    session.facing = "east"
    blocked = adventure.move_forward(session)
    assert not blocked.moved
    assert session.position == (2, 3)
    assert session.event_flags == {"first_room_entered": True}

    session.facing = "north"
    for _ in range(3):
        assert adventure.move_forward(session).moved
    session.facing = "east"
    assert adventure.move_forward(session).moved
    assert session.position == (3, 6)
    assert session.active_encounter_id is None
    assert "chest" in adventure.scene_for_session(session)["pages"][0]["text"].lower()
    assert session.event_flags == {"first_room_entered": True}
    assert (
        adventure.search(session, "treasure-chest").encounter_id
        == "first_room_treasure"
    )
    assert encounter_rules.resolve_encounter(session, "open", lambda low, high: 1)

    session.position = (2, 1)
    session.facing = "south"
    exit_doorway = adventure.move_forward(session)
    assert not exit_doorway.moved
    assert exit_doorway.exit_area_id == adventure.DUNGEON_ENTRANCE_ID
    assert exit_doorway.encounter_id == "room_exit"
    assert session.position == (2, 1)
