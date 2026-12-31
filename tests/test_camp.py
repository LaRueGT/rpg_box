"""Camp rules and navigation between exploration, camp, and the character sheet."""

import pytest
from direct.showbase.MessengerGlobal import messenger
from direct.showbase.ShowBase import ShowBase
from panda3d.core import loadPrcFileData

from client_support import make_test_character
from master_fsm import MasterFSM
from model.character import Character
from model.game_session import GameSession
from model.party import Party
from rules import adventure, camp_rules, encounter_rules, time_rules


BED_CELL = (1, 10)
EIGHT_HOURS = 8 * 3600


def _session(position=BED_CELL, damage=(0, 4, 15)):
    party = Party()
    for amount in damage:
        member = Character()
        member.max_hp = 10
        member.damage_taken = amount
        party.add_member(member)
    return GameSession(party, area_id=adventure.FIRST_ROOM_ID, position=position)


def _click(page, label):
    button = next(b for b in page.buttons._items if b["text"] == label)
    button["command"](*button["extraArgs"])


def _labels(page):
    return [button["text"] for button in page.buttons._items]


def test_bed_cell_is_the_safe_rest_area():
    world_map = adventure.FIRST_ROOM_MAP
    cell = world_map.cell_at(BED_CELL)
    assert world_map.cell_at((2, 9)).encounter_id == "rocks_fall"
    assert cell.boundaries["south"].kind == cell.boundaries["west"].kind == "wall"
    assert [obj.model for obj in cell.objects] == ["bed.egg"]
    assert "safe place to rest" in cell.description
    assert [c.position for c in world_map.cells if c.safe_rest] == [BED_CELL]
    assert camp_rules.is_safe_rest_area(_session())
    assert not camp_rules.is_safe_rest_area(_session((2, 10)))


@pytest.mark.parametrize("position", [BED_CELL, (2, 1)])
def test_rest_passes_eight_hours_and_heals_the_party(position):
    session = _session(position)
    session.elapsed_seconds = 100
    result = camp_rules.rest(session)
    assert result == camp_rules.RestResult(True, EIGHT_HOURS, 14)
    assert session.elapsed_seconds == 100 + EIGHT_HOURS
    assert [m.damage_taken for m in session.party.members] == [0, 0, 0]
    assert camp_rules.rest(session).healed == 0


def test_camp_is_refused_outside_the_map_and_during_encounters():
    outside = GameSession(Party())
    busy = _session()
    encounter_rules.enter_encounter(busy, "test_guard")
    for session in (outside, busy):
        assert not camp_rules.can_camp(session)
        assert camp_rules.rest(session) == camp_rules.RestResult()
        assert session.elapsed_seconds == 0
    assert busy.party.members[1].damage_taken == 4
    assert not camp_rules.is_safe_rest_area(outside)


def test_time_rules():
    session = GameSession(Party())
    time_rules.advance_time(session, time_rules.TURN)
    assert session.elapsed_seconds == 600
    assert time_rules.movement_seconds(10, 120) == 50
    assert time_rules.movement_seconds(10, 90) == 67
    with pytest.raises(ValueError):
        time_rules.advance_time(session, -1)


def test_camp_flow(monkeypatch):
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    fsm = None
    try:
        fsm = MasterFSM(base)
        members = [make_test_character() for _ in range(2)]
        members[1].name = "Second"
        members[1].damage_taken = 6
        fsm._game.session.party.members.extend(members)
        session = fsm._game.session
        adventure.apply_choice(session, adventure.ENTER_ROOM_CHOICE)
        session.position, session.facing = BED_CELL, "west"
        fsm.request("Exploration")

        messenger.send("arrow_down")
        _click(fsm.exploration_page, "Encamp")
        assert fsm.state == "Camp"
        assert fsm.exploration_page is None
        page = fsm.camp_page
        camp_buttons = ["Save", "View", "Rest", "Exit"]
        assert _labels(page) == camp_buttons
        assert "safe place to rest" in page.story_label["text"]
        messenger.send("enter")
        messenger.send("w")
        assert _labels(page) == camp_buttons
        assert session.position == BED_CELL

        _click(page, "Save")
        assert "not available" in page.story_label["text"]
        assert session.elapsed_seconds == 0

        for close in ("escape", "button"):
            _click(page, "View")
            assert page._character_sheet.selected_id == fsm.client.state.party[1].id
            assert page.buttons.isHidden()
            if close == "escape":
                messenger.send("escape")
            else:
                page._character_sheet.back_button["command"]()
            assert fsm.state == "Camp" and fsm.camp_page is page
            assert page._character_sheet is None
            assert not page.buttons.isHidden()

        _click(page, "Rest")
        assert session.elapsed_seconds == EIGHT_HOURS
        assert members[1].current_hp == members[1].max_hp
        assert page.party_hp_labels[1]["text"] == str(members[1].max_hp)
        assert "TIME  8:00 PM" in page.status_label["text"]
        assert "8 hours" in page.story_label["text"]
        assert "healed" in page.story_label["text"]
        _click(page, "Rest")
        assert "full health" in page.story_label["text"]

        _click(page, "Exit")
        assert fsm.state == "Exploration" and fsm.camp_page is None
        assert (session.position, session.facing) == (BED_CELL, "west")
        assert fsm.exploration_page.selected_member_index == 1
        assert "TIME  4:00 AM" in fsm.exploration_page.status_label["text"]

        _click(fsm.exploration_page, "Encamp")
        messenger.send("escape")
        assert fsm.state == "Exploration"

        def interrupted(game):
            encounter_rules.enter_encounter(game, "test_guard")
            return camp_rules.RestResult(encounter_id="test_guard")

        monkeypatch.setattr(camp_rules, "rest", interrupted)
        _click(fsm.exploration_page, "Encamp")
        _click(fsm.camp_page, "Rest")
        assert fsm.state == "Encounter" and fsm.camp_page is None
    finally:
        if fsm is not None:
            fsm.request("Off")
        base.destroy()
