import json
from dataclasses import replace

import pytest

from model.encounter import Choice, Combat, OpenTreasure, SetFlag
from model.game_session import GameSession
from model.item import Item, ItemType
from model.party import Party
from rules import adventure, encounter_data, encounter_rules
from rules.encounters import treasure


def test_mapped_chest_rolls_once_and_completes():
    session = GameSession(Party())
    chest = adventure.FIRST_ROOM_MAP.cell_at((3, 6)).objects[0].search.encounter_id
    assert encounter_rules.enter_encounter(session, chest).subtype == "treasure"
    rolls = iter((1, 6))
    assert encounter_rules.resolve_encounter(session, "open", lambda low, high: next(rolls))
    assert [item.name for item in session.pending_treasure] == ["Dagger", "Gem"]
    assert all(isinstance(item, Item) for item in session.pending_treasure)
    assert session.pending_treasure[0].item_type == ItemType.WEAPON
    assert not encounter_rules.resolve_encounter(
        session, "open", lambda low, high: next(rolls)
    )
    assert encounter_rules.enter_encounter(session, chest) is None


def test_empty_treasure_and_unclaimed_guard(monkeypatch):
    monkeypatch.setitem(encounter_data.TREASURE_TABLES, "empty", ())
    choice = Choice("Open", "open", (OpenTreasure("empty"),))
    definition = replace(
        encounter_data.ENCOUNTERS["test_guard"], id="empty", choices=(choice,)
    )
    monkeypatch.setitem(encounter_data.ENCOUNTERS, "empty", definition)
    session = GameSession(Party(), pending_treasure=[])
    encounter_rules.enter_encounter(session, "empty")
    with pytest.raises(ValueError):
        encounter_rules.resolve_encounter(session, "open")
    assert session.active_encounter_id == "empty"
    session.pending_treasure = None
    assert encounter_rules.resolve_encounter(session, "open")
    assert session.pending_treasure == []


def test_unsupported_effect_does_not_roll_treasure_or_apply(monkeypatch):
    choice = Choice(
        "Open",
        "open",
        (
            SetFlag("changed"),
            OpenTreasure("first_room_chest"),
            Combat("fight"),
        ),
    )
    definition = replace(
        encounter_data.ENCOUNTERS["test_guard"], id="unsupported", choices=(choice,)
    )
    monkeypatch.setitem(encounter_data.ENCOUNTERS, definition.id, definition)
    session = GameSession(Party())
    encounter_rules.enter_encounter(session, definition.id)

    def no_roll(low, high):
        raise AssertionError("treasure should not be rolled")

    with pytest.raises(NotImplementedError):
        encounter_rules.resolve_encounter(session, "open", no_roll)
    assert session.event_flags == {} and session.pending_treasure is None
    assert (
        session.active_encounter_id == definition.id
        and not session.completed_encounters
    )


def test_bad_treasure_roll_does_not_apply_effects(monkeypatch):
    choice = Choice(
        "Open",
        "open",
        (SetFlag("changed"), OpenTreasure("first_room_chest")),
    )
    definition = replace(
        encounter_data.ENCOUNTERS["test_guard"], id="badroll", choices=(choice,)
    )
    monkeypatch.setitem(encounter_data.ENCOUNTERS, definition.id, definition)
    session = GameSession(Party())
    encounter_rules.enter_encounter(session, definition.id)
    with pytest.raises(ValueError):
        encounter_rules.resolve_encounter(session, "open", lambda low, high: 7)
    assert session.event_flags == {} and session.pending_treasure is None
    assert session.active_encounter_id == definition.id


@pytest.mark.parametrize(
    "mutation",
    [
        lambda data: data["encounters"].append(data["encounters"][0]),
        lambda data: data["treasure_tables"].append(data["treasure_tables"][0]),
        lambda data: data["encounters"][0].update(subtype="unknown"),
        lambda data: data["encounters"][0].update(chance=True),
        lambda data: data["encounters"][0].update(choices=[]),
        lambda data: data["encounters"][-1]["choices"][0]["effects"][0].update(
            table_id="missing"
        ),
        lambda data: data["treasure_tables"][0]["entries"][0].update(maximum=7),
        lambda data: data["treasure_tables"][0]["entries"][0]["item"].update(
            item_type="invalid"
        ),
        lambda data: data["treasure_tables"][0]["entries"][0].update(sides=True),
        lambda data: next(e for e in data["encounters"] if e["id"] == "rocks_fall")[
            "saving_throw_damage"
        ].update(saving_throw="invalid"),
        lambda data: next(e for e in data["encounters"] if e["id"] == "rocks_fall")[
            "saving_throw_damage"
        ].update(sides=1),
        lambda data: next(e for e in data["encounters"] if e["id"] == "rocks_fall")[
            "saving_throw_damage"
        ].update(modifier=-2),
    ],
)
def test_invalid_data_rejected(tmp_path, mutation):
    data = json.loads(encounter_data.ENCOUNTER_DATA_PATH.read_text())
    mutation(data)
    path = tmp_path / "encounters.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        encounter_data.load_encounters(path)


def test_roll_treasure_is_independent_and_returns_fresh_items():
    first = treasure.roll_treasure("first_room_chest", lambda low, high: 1)
    second = treasure.roll_treasure("first_room_chest", lambda low, high: 1)
    assert [item.name for item in first] == ["Dagger"]
    assert first[0] is not second[0]


@pytest.mark.parametrize("facing", ["north", "east", "south", "west", None, "missing"])
def test_teleport_authored_facing(tmp_path, facing):
    data = json.loads(encounter_data.ENCOUNTER_DATA_PATH.read_text())
    effect = next(e for e in data["encounters"] if e["id"] == "entrance_door")[
        "choices"
    ][0]["effects"][0]
    if facing == "missing":
        del effect["facing"]
    else:
        effect["facing"] = facing
    path = tmp_path / "encounters.json"
    path.write_text(json.dumps(data))
    if facing is None:
        with pytest.raises(ValueError):
            encounter_data.load_encounters(path)
    else:
        definitions, _ = encounter_data.load_encounters(path)
        assert definitions["entrance_door"].choices[0].effects[0].facing == (
            None if facing == "missing" else facing
        )


@pytest.mark.parametrize("facing", ["up", "NORTH", "", 1, True, [], {}])
def test_invalid_teleport_facing_rejected(tmp_path, facing):
    data = json.loads(encounter_data.ENCOUNTER_DATA_PATH.read_text())
    next(e for e in data["encounters"] if e["id"] == "entrance_door")["choices"][0][
        "effects"
    ][0]["facing"] = facing
    path = tmp_path / "encounters.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        encounter_data.load_encounters(path)
