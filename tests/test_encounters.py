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
    result = adventure.move_forward(session)
    assert result.encounter_id == "test_guard"
    assert session.position == (1, 2)
    assert not adventure.move_forward(session).moved
    assert not encounters.resolve_encounter(session, "wrong")
    assert encounters.resolve_encounter(session, "resolve")
    assert session.position == (1, 2)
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
        assert fsm.state == "Encounter"
        assert fsm.game_session.position == (1, 2)
        messenger.send("escape")
        assert fsm.state == "Main"
        fsm.main_begin_adventuring()
        assert fsm.state == "Encounter"
        page = fsm.matte_menu_page
        assert page.story_label["text"] == "test encounter!"
        assert page._art_card is not None
        assert len(page.buttons._items) == 1
        button = page.buttons._items[0]
        assert button["text"] == "resolve"
        button["command"](*button["extraArgs"])
        assert fsm.state == "Exploration"
        assert fsm.game_session.position == (1, 2)
        assert fsm.game_session.facing == "north"
        assert "faint scratches" in fsm.exploration_page.story_label["text"]
        messenger.send("s")
        messenger.send("w")
        messenger.send("s")
        messenger.send("w")
        assert fsm.state == "Exploration"
    finally:
        if fsm is not None:
            fsm.request("Off")
        base.destroy()