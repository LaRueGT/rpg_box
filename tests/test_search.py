import json

import pytest

from model.game_session import GameSession
from model.party import Party
from model.world_map import FIRST_ROOM_MAP_PATH, load_world_map
from rules import adventure, dice, encounter_rules


def session(position=(3, 6), facing="north"):
    return GameSession(Party(), area_id=adventure.FIRST_ROOM_ID, position=position, facing=facing)


def test_options_and_invalid_searches():
    game = session()
    assert adventure.search_options(game) == [("Floor", "floor"), ("Wall", "wall"), ("Wooden chest", "treasure-chest")]
    game.facing = "west"
    assert ("Wall", "wall") not in adventure.search_options(game)
    assert not adventure.search(game, "wall").accepted
    assert not adventure.search(game, "unknown").accepted
    assert game.elapsed_seconds == 0
    game.active_encounter_id = "test_guard"
    assert not adventure.search(game, "floor").accepted
    assert game.elapsed_seconds == 0
    game.active_encounter_id = None
    game.area_id = "elsewhere"
    assert adventure.search_options(game) == []
    assert not adventure.search(game, "floor").accepted


def test_chest_search_can_reopen_completed_encounter():
    game = session()
    result = adventure.search(game, "treasure-chest")
    assert result.accepted and result.encounter_id == "first_room_treasure"
    assert game.elapsed_seconds == 600
    assert encounter_rules.resolve_encounter(game, "open", lambda low, high: 1)
    remaining = game.pending_treasure
    remaining.pop()
    game.pending_treasure = None
    result = adventure.search(game, "treasure-chest")
    assert result.accepted and result.encounter_id == "first_room_treasure"
    assert game.elapsed_seconds == 1200
    def no_roll(low, high):
        raise AssertionError("Reopening must not roll new treasure")
    assert encounter_rules.resolve_encounter(game, "open", no_roll)
    assert game.pending_treasure is remaining


def test_authored_discovery_odds_and_floor_timing(tmp_path, monkeypatch):
    data = json.loads(FIRST_ROOM_MAP_PATH.read_text())
    cell = next(cell for cell in data["cells"] if (cell["x"], cell["y"]) == (3, 6))
    cell["floor_search"] = {"encounter_id": "test_guard", "chance": 0.5}
    path = tmp_path / "map.json"
    path.write_text(json.dumps(data))
    monkeypatch.setattr(adventure, "FIRST_ROOM_MAP", load_world_map(path))
    game = session()
    monkeypatch.setattr(dice, "default_roll_chance", lambda: 0.5)
    result = adventure.search(game, "floor")
    assert result.accepted and result.encounter_id is None
    assert game.elapsed_seconds == 600
    monkeypatch.setattr(dice, "default_roll_chance", lambda: 0.49)
    result = adventure.search(game, "floor")
    assert result.accepted and result.encounter_id == "test_guard"
    assert game.elapsed_seconds == 1200


def test_wall_and_object_discoveries_and_zero_chance(tmp_path, monkeypatch):
    data = json.loads(FIRST_ROOM_MAP_PATH.read_text())
    cell = next(cell for cell in data["cells"] if (cell["x"], cell["y"]) == (3, 6))
    cell["boundaries"]["north"]["search"] = {"encounter_id": "test_guard", "chance": 0}
    cell["objects"].append({"id": "statue", "model": "statue.egg", "search_label": "Statue",
                            "search": {"encounter_id": "test_guard"}})
    path = tmp_path / "map.json"
    path.write_text(json.dumps(data))
    monkeypatch.setattr(adventure, "FIRST_ROOM_MAP", load_world_map(path))
    game = session()
    assert ("Statue", "statue") in adventure.search_options(game)
    assert adventure.search(game, "wall").encounter_id is None
    assert adventure.search(game, "statue").encounter_id == "test_guard"
    assert game.elapsed_seconds == 1200


@pytest.mark.parametrize("chance", [-0.1, 1.1, True, "0.5"])
def test_invalid_search_chance_rejected(tmp_path, chance):
    data = json.loads(FIRST_ROOM_MAP_PATH.read_text())
    data["cells"][0]["floor_search"] = {"encounter_id": "test_guard", "chance": chance}
    path = tmp_path / "map.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="chance"):
        load_world_map(path)