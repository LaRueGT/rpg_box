"""Encounter triggers, session state, and the exploration-to-scene loop."""

from dataclasses import replace

import pytest
from direct.showbase.MessengerGlobal import messenger
from direct.showbase.ShowBase import ShowBase
from panda3d.core import loadPrcFileData

from model.game_session import GameSession
from model.party import Party
from rules import adventure, encounters


def test_test_encounter_triggers_once_per_session():
    session = GameSession(Party())
    adventure.apply_choice(session, adventure.ENTER_ROOM_CHOICE)
    assert adventure.move_forward(session).moved
    result = adventure.move_forward(session)
    assert result.encounter_id == "test_guard"
    assert session.position == (2, 3)
    assert not adventure.move_forward(session).moved
    assert not encounters.resolve_encounter(session, "wrong")
    assert encounters.resolve_encounter(session, "resolve")
    assert session.position == (2, 3)
    session.facing = "south"
    assert adventure.move_forward(session).moved
    session.facing = "north"
    assert adventure.move_forward(session).encounter_id is None
    assert encounters.enter_encounter(GameSession(Party()), "test_guard") is not None


def test_repeatable_and_chance_encounters(monkeypatch):
    test = replace(encounters.ENCOUNTERS["test_guard"], id="chance", once=False, chance=.5)
    monkeypatch.setitem(encounters.ENCOUNTERS, test.id, test)
    session = GameSession(Party())
    assert encounters.enter_encounter(session, "missing") is None
    assert encounters.enter_encounter(session, "chance", lambda: .5) is None
    assert encounters.enter_encounter(session, "chance", lambda: .49) == test
    assert encounters.enter_encounter(session, "chance", lambda: 0) is None
    assert encounters.resolve_encounter(session, "resolve")
    assert encounters.enter_encounter(session, "chance", lambda: 0) == test
    with pytest.raises(ValueError):
        replace(test, chance=1.1)


def test_choice_roll_branches_and_invalid_ranges():
    damage = encounters.Damage("front", 3)
    reward = encounters.ItemReward("key", "front")
    roll = encounters.DiceRoll(6, (
        encounters.RollOutcome(2, 6, (damage,)),
        encounters.RollOutcome(7, 12, (reward,)),
    ), count=2)
    choice = encounters.Choice("Try", "try", (encounters.SetFlag("tried"),), roll)
    assert encounters.choice_effects(choice, lambda low, high: 1) == (encounters.SetFlag("tried"), damage)
    assert encounters.choice_effects(choice, lambda low, high: 6) == (encounters.SetFlag("tried"), reward)
    with pytest.raises(ValueError):
        encounters.choice_effects(choice, lambda low, high: 7)
    with pytest.raises(ValueError):
        encounters.DiceRoll(6, (encounters.RollOutcome(1, 3), encounters.RollOutcome(3, 6)))
    with pytest.raises(ValueError):
        encounters.DiceRoll(6, (encounters.RollOutcome(1, 5),))


def test_unimplemented_effect_does_not_partially_resolve(monkeypatch):
    choice = encounters.Choice("Fight", "fight", (
        encounters.Teleport("elsewhere", (1, 1), "north"), encounters.Combat("ambush"),
    ))
    definition = replace(encounters.ENCOUNTERS["test_guard"], id="ambush", choices=(choice,))
    monkeypatch.setitem(encounters.ENCOUNTERS, definition.id, definition)
    session = GameSession(Party())
    encounters.enter_encounter(session, "ambush")
    with pytest.raises(NotImplementedError):
        encounters.resolve_encounter(session, "fight")
    assert session.area_id == "dungeon_entrance"
    assert session.active_encounter_id == "ambush"
    assert not session.completed_encounters


@pytest.mark.parametrize("facing, expected", [("east", "east"), (None, "south")])
def test_teleport_facing_and_legacy_default(monkeypatch, facing, expected):
    effect = encounters.Teleport("elsewhere", (3, 4), facing)
    choice = encounters.Choice("Go", "go", (effect,))
    definition = replace(encounters.ENCOUNTERS["test_guard"], id="portal", choices=(choice,))
    monkeypatch.setitem(encounters.ENCOUNTERS, definition.id, definition)
    session = GameSession(Party(), facing="south")
    encounters.enter_encounter(session, definition.id)
    assert encounters.resolve_encounter(session, "go")
    assert (session.area_id, session.position, session.facing) == ("elsewhere", (3, 4), expected)


def test_teleport_constructor_validates_facing():
    assert encounters.Teleport("elsewhere", (1, 2)).facing is None
    with pytest.raises(ValueError):
        encounters.Teleport("elsewhere", (1, 2), "up")


def test_door_encounter_is_loaded_from_map():
    boundary = adventure.FIRST_ROOM_MAP.boundary_at(adventure.FIRST_ROOM_START, "south")
    assert boundary.encounter_id == "room_exit"


def test_encounter_exploration_ui_round_trip():
    from master_fsm import MasterFSM

    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    fsm = None
    try:
        fsm = MasterFSM(base)
        fsm.adventure_party.members.append(fsm._make_test_character())
        adventure.apply_choice(fsm.game_session, adventure.ENTER_ROOM_CHOICE)
        fsm.request("Exploration")
        messenger.send("w")
        messenger.send("w")
        assert fsm.state == "Encounter"
        assert fsm.game_session.position == (2, 3)
        messenger.send("escape")
        assert fsm.state == "Main"
        fsm.main_begin_adventuring()
        assert fsm.state == "Encounter"
        page = fsm.matte_menu_page
        assert page.story_label["text"] == "test encounter!"
        assert page._art_card is not None
        assert len(page.buttons._items) == 2
        assert page.buttons._items[0]["text"] == "View"
        button = page.buttons._items[1]
        assert button["text"] == "resolve"
        button["command"](*button["extraArgs"])
        assert fsm.state == "Exploration"
        assert fsm.game_session.position == (2, 3)
        assert fsm.game_session.facing == "north"
        assert "opens into a room" in fsm.exploration_page.story_label["text"]
        messenger.send("s")
        messenger.send("w")
        messenger.send("s")
        messenger.send("w")
        assert fsm.state == "Exploration"
        messenger.send("combat_test_requested")
        assert fsm.state == "Combat"
        combat_page = fsm.combat_page
        assert "COMBAT TEST" in combat_page.story_label["text"]
        done = next(button for button in combat_page.buttons._items
                    if button["text"] == "Done")
        done["command"](*done["extraArgs"])
        assert fsm.state == "Exploration"
        assert fsm.combat_page is None
    finally:
        if fsm is not None:
            fsm.request("Off")
        base.destroy()


def test_rocks_damage_visible_during_and_after_encounter(monkeypatch):
    from master_fsm import MasterFSM

    rolls = iter((1, 4))
    monkeypatch.setattr(encounters, "randint", lambda low, high: next(rolls))
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    fsm = None
    try:
        fsm = MasterFSM(base)
        member = fsm._make_test_character()
        fsm.adventure_party.members.append(member)
        adventure.apply_choice(fsm.game_session, adventure.ENTER_ROOM_CHOICE)
        fsm.game_session.position = (2, 8)
        fsm.request("Exploration")
        assert fsm.exploration_page.party_hp_labels[0]["text"] == "8"
        messenger.send("w")
        assert fsm.state == "Encounter"
        assert member.current_hp == 4
        assert fsm.matte_menu_page.party_hp_labels[0]["text"] == "4"
        assert "paralysis/petrify save 1" in fsm.matte_menu_page.story_label["text"]
        assert "takes 4 damage" in fsm.matte_menu_page.story_label["text"]
        assert encounters.resolve_encounter(fsm.game_session, "resolve")
        fsm.request("Exploration")
        assert fsm.exploration_page.party_hp_labels[0]["text"] == "4"
        assert fsm.game_session.party.members[0] is member
    finally:
        if fsm is not None:
            fsm.request("Off")
        base.destroy()