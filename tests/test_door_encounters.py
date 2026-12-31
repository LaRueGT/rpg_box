"""Integration of door encounters with adventure navigation."""

from dataclasses import replace
from types import SimpleNamespace

from direct.showbase.MessengerGlobal import messenger
from direct.showbase.ShowBase import ShowBase
from panda3d.core import loadPrcFileData

from master_fsm import MasterFSM
from model.game_session import GameSession
from model.party import Party
from rules import adventure, encounter_data, encounter_rules
from ui.pages.exploration_page import ExplorationPage


def test_begin_and_resume_entrance_encounter(monkeypatch):
    session = GameSession(Party())
    door = replace(encounter_data.ENCOUNTERS["test_guard"], id="entrance_door", once=False)
    monkeypatch.setitem(encounter_data.ENCOUNTERS, door.id, door)
    monkeypatch.setattr("adventure_fsm.ensure_textures", lambda: None)
    requests = []
    fsm = SimpleNamespace(adventure_party=SimpleNamespace(members=[object()]),
                          game_session=session, request=requests.append)

    MasterFSM.main_begin_adventuring(fsm)
    assert session.active_encounter_id == "entrance_door"
    assert requests == ["Encounter"]
    MasterFSM.main_begin_adventuring(fsm)
    assert requests == ["Encounter", "Encounter"]


def test_exit_boundary_starts_its_encounter(monkeypatch):
    session = GameSession(Party(), area_id=adventure.FIRST_ROOM_ID,
                          position=adventure.FIRST_ROOM_START, facing="south")
    boundary = SimpleNamespace(kind="doorway", target_area_id=adventure.DUNGEON_ENTRANCE_ID,
                               encounter_id="custom_exit")
    monkeypatch.setattr(adventure, "FIRST_ROOM_MAP", SimpleNamespace(
        boundary_at=lambda position, facing: boundary, cell_at=lambda position: None))
    door = replace(encounter_data.ENCOUNTERS["test_guard"], id="custom_exit", once=False)
    monkeypatch.setitem(encounter_data.ENCOUNTERS, door.id, door)
    result = adventure.move_forward(session)
    assert result.encounter_id == "custom_exit"
    assert session.active_encounter_id == "custom_exit"
    assert session.area_id == adventure.FIRST_ROOM_ID


def test_exploration_dispatches_door_encounter_before_exit_prompt(monkeypatch):
    sent = []
    monkeypatch.setattr(adventure, "move_forward", lambda session: adventure.MovementResult(
        exit_area_id=adventure.DUNGEON_ENTRANCE_ID, encounter_id="room_exit"))
    monkeypatch.setattr("ui.pages.exploration_page.messenger.send",
                        lambda event, args: sent.append((event, args)))
    ExplorationPage._move_forward(SimpleNamespace(session=object()))
    assert sent == [("encounter_started", ["room_exit"])]


def test_resolution_routes_by_area_and_restarts_entrance(monkeypatch):
    session = GameSession(Party(), area_id=adventure.FIRST_ROOM_ID,
                          active_encounter_id="room_exit")
    door = replace(encounter_data.ENCOUNTERS["test_guard"], id="entrance_door", once=False)
    monkeypatch.setitem(encounter_data.ENCOUNTERS, door.id, door)
    requests = []
    fsm = SimpleNamespace(game_session=session, request=requests.append)

    def resolve(session, choice):
        if choice == "invalid":
            return False
        session.active_encounter_id = None
        if choice == "exit":
            session.area_id = adventure.DUNGEON_ENTRANCE_ID
        return True

    monkeypatch.setattr(encounter_rules, "resolve_encounter", resolve)
    MasterFSM.handle_encounter_choice(fsm, "invalid")
    assert requests == []
    MasterFSM.handle_encounter_choice(fsm, "cancel")
    assert requests == ["Exploration"]
    session.active_encounter_id = "room_exit"
    MasterFSM.handle_encounter_choice(fsm, "exit")
    assert session.active_encounter_id == "entrance_door"
    assert requests == ["Exploration", "Encounter"]


def test_door_encounters_full_round_trip():
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    fsm = None
    try:
        fsm = MasterFSM(base)
        fsm.adventure_party.members.append(fsm._make_test_character())
        fsm.main_begin_adventuring()
        assert fsm.state == "Encounter"
        assert fsm.game_session.active_encounter_id == "entrance_door"
        messenger.send("escape")
        assert fsm.state == "Main"
        fsm.main_begin_adventuring()
        assert fsm.game_session.active_encounter_id == "entrance_door"
        fsm.handle_encounter_choice("enter_room")
        assert fsm.state == "Exploration"
        assert fsm.game_session.event_flags["first_room_entered"]
        messenger.send("s")
        messenger.send("w")
        assert fsm.game_session.active_encounter_id == "room_exit"
        fsm.handle_encounter_choice("stay")
        assert fsm.state == "Exploration"
        assert fsm.game_session.area_id == adventure.FIRST_ROOM_ID
        messenger.send("w")
        assert fsm.game_session.active_encounter_id == "room_exit"
        fsm.handle_encounter_choice("exit_room")
        assert fsm.state == "Encounter"
        assert fsm.game_session.area_id == adventure.DUNGEON_ENTRANCE_ID
        assert fsm.game_session.active_encounter_id == "entrance_door"
        fsm.handle_encounter_choice("enter_room")
        assert fsm.state == "Exploration"
        assert fsm.game_session.position == adventure.FIRST_ROOM_START
    finally:
        if fsm is not None:
            fsm.request("Off")
        base.destroy()


def test_authored_door_choices_apply_facing_only_when_travelling():
    session = GameSession(Party(), facing="west")
    encounter_rules.enter_encounter(session, "entrance_door")
    assert encounter_rules.resolve_encounter(session, "enter_room")
    assert (session.area_id, session.position, session.facing) == ("first_room", adventure.FIRST_ROOM_START, "north")
    session.facing = "south"
    encounter_rules.enter_encounter(session, "room_exit")
    assert not encounter_rules.resolve_encounter(session, "invalid")
    assert encounter_rules.resolve_encounter(session, "stay")
    assert (session.area_id, session.position, session.facing) == ("first_room", adventure.FIRST_ROOM_START, "south")
    encounter_rules.enter_encounter(session, "room_exit")
    assert encounter_rules.resolve_encounter(session, "exit_room")
    assert (session.area_id, session.position, session.facing) == ("dungeon_entrance", (0, 0), "north")