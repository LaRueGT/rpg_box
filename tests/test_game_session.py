"""Tests for adventure session state and the first scene transition."""

from types import SimpleNamespace

from client_support import FsmStub, connect, enter_first_room, party_of, room_session
from model.character import Character
from model.game_session import GameSession
from model.item import Item
from model.party import Party
from rules import adventure, encounter_rules


def test_game_session_keeps_party_location_direction_and_independent_flags():
    party = Party()
    session = GameSession(party)

    assert session.party is party
    assert session.area_id == adventure.DUNGEON_ENTRANCE_ID
    assert session.position == (0, 0)
    assert session.facing == "north"
    assert session.event_flags == {}

    session.event_flags["door_open"] = True
    another_session = GameSession(party)
    assert another_session.event_flags == {}


def test_dungeon_entrance_scene_uses_doorway_art():
    scene = adventure.scene_for_session(GameSession(Party()))

    assert scene["pages"][0]["art"] == "assets/scenes/stone_doorway.png"


def test_turning_is_free_cardinal_and_blocked_during_encounters():
    session = GameSession(Party(), area_id=adventure.FIRST_ROOM_ID, elapsed_seconds=17)
    for offset, expected in ((-1, "west"), (1, "north"), (2, "south"), (1, "west")):
        assert adventure.turn(session, offset)
        assert session.facing == expected
        assert session.elapsed_seconds == 17
    assert not adventure.turn(session, 3)
    session.active_encounter_id = "test_guard"
    assert not adventure.turn(session, 1)
    assert session.facing == "west"
    assert session.elapsed_seconds == 17


def test_test_page_room_entry_uses_map_start_facing(monkeypatch):
    from dataclasses import replace

    monkeypatch.setattr(adventure, "FIRST_ROOM_MAP", replace(adventure.FIRST_ROOM_MAP, start_facing="south"))
    session = GameSession(Party())
    assert adventure.apply_choice(session, adventure.ENTER_ROOM_CHOICE).accepted
    assert session.facing == "south"


def test_movement_clock_uses_slowest_member_and_only_advances_on_movement():
    party = Party()
    fast, slow = Character(), Character()
    slow.inventory.add(Item("coin", quantity=500))
    party.members.extend([fast, slow])
    session = GameSession(party)
    assert session.elapsed_seconds == 0
    assert session.time_display == "12:00 PM"
    enter_first_room(session)
    session.completed_encounters.update({"test_guard", "first_room_treasure"})
    assert adventure.move_forward(session).moved
    assert session.elapsed_seconds == 67
    assert session.time_display == "12:01 PM"
    session.facing = "east"
    assert not adventure.move_forward(session).moved
    assert session.elapsed_seconds == 67
    session.facing = "south"
    assert adventure.move_forward(session).moved
    assert session.elapsed_seconds == 134


def test_clock_wraps_at_midnight_and_over_multiple_days():
    session = GameSession(Party(), elapsed_seconds=12 * 3600)
    assert session.time_display == "12:00 AM"
    session.elapsed_seconds += 25 * 3600 + 59 * 60 + 59
    assert session.time_display == "1:59 AM"


def test_immobile_party_cannot_enter_a_cell():
    party = Party()
    party.members.append(SimpleNamespace(movement_rate=0))
    session = enter_first_room(GameSession(party))
    assert not adventure.move_forward(session).moved
    assert session.position == adventure.FIRST_ROOM_START
    assert session.elapsed_seconds == 0


def test_encounter_cell_advances_time_before_encounter():
    session = enter_first_room(GameSession(Party()))
    assert adventure.move_forward(session).moved
    result = adventure.move_forward(session)
    assert result.moved and result.encounter_id == "test_guard"
    assert session.elapsed_seconds == 100
    assert not adventure.move_forward(session).moved
    assert session.elapsed_seconds == 100


def test_matte_status_includes_session_time():
    from ui.pages.matte_menu_page import MatteMenu

    session = GameSession(Party(), elapsed_seconds=61)
    page = SimpleNamespace(client=connect(session))
    assert "TIME  12:01 PM" in MatteMenu._status_text(page)


def test_party_panel_refreshes_damage_and_equipped_ac():
    from direct.showbase.ShowBase import ShowBase
    from panda3d.core import loadPrcFileData
    from model.character import Character
    from model.item import EquipmentSlot, Item, ItemType
    from rules.equipment_rules import equip_item
    from ui.gui import GuiRoot
    from ui.pages.matte_menu_page import MatteMenu

    character = Character()
    character.name = "Hero"
    character.max_hp = 10
    armor = character.inventory.add(Item("Plate mail", 0, item_type=ItemType.ARMOR))
    equip_item(character, armor, EquipmentSlot.BODY_ARMOR)
    party = Party()
    party.members.append(character)
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    try:
        page = MatteMenu(base, GuiRoot(base), connect(GameSession(party)), scene={"text": ""})
        character.damage_taken = 4
        page.client.refresh()
        page._refresh_party_panel()
        assert "Hero" in page.party_labels[0]["text"]
        assert page.party_labels[0]["text"].split()[-1] == "3"
        assert page.party_hp_labels[0]["text"] == "6"
    finally:
        if page is not None:
            page.destroy()
        base.destroy()


def test_entrance_door_updates_session_and_returns_room_scene():
    session = GameSession(Party())
    encounter_rules.enter_encounter(session, adventure.ENTRANCE_DOOR_ENCOUNTER_ID)

    assert encounter_rules.resolve_encounter(session, adventure.ENTER_ROOM_CHOICE)
    assert session.area_id == adventure.FIRST_ROOM_ID
    assert session.position == adventure.FIRST_ROOM_START
    assert session.facing == "north"
    assert session.event_flags["first_room_entered"] is True
    assert session.active_encounter_id is None
    scene = adventure.scene_for_session(session)
    assert scene["choices"] == []
    assert "hallway" in scene["pages"][0]["text"]


def test_unknown_or_repeated_door_choice_does_not_change_session():
    session = GameSession(Party())
    encounter_rules.enter_encounter(session, adventure.ENTRANCE_DOOR_ENCOUNTER_ID)
    original_state = (
        session.area_id,
        session.position,
        session.facing,
        session.event_flags.copy(),
        session.active_encounter_id,
    )

    assert not encounter_rules.resolve_encounter(session, "unrecognized")
    assert (
        session.area_id,
        session.position,
        session.facing,
        session.event_flags,
        session.active_encounter_id,
    ) == original_state

    enter_first_room(session)
    room_state = (
        session.area_id,
        session.position,
        session.facing,
        session.event_flags.copy(),
    )
    assert not encounter_rules.resolve_encounter(session, adventure.ENTER_ROOM_CHOICE)
    assert (
        session.area_id,
        session.position,
        session.facing,
        session.event_flags,
    ) == room_state


def test_entering_adventure_again_shows_the_session_room():
    session = enter_first_room(GameSession(Party()))

    scene = adventure.scene_for_session(session)

    assert scene["choices"] == []
    assert "hallway" in scene["pages"][0]["text"]


def test_exit_and_reenter_room_preserves_visit_flag():
    session = GameSession(Party())
    encounter_rules.enter_encounter(session, adventure.ENTRANCE_DOOR_ENCOUNTER_ID)
    assert not encounter_rules.resolve_encounter(session, adventure.EXIT_ROOM_CHOICE)
    enter_first_room(session)
    encounter_rules.enter_encounter(session, "room_exit")
    assert encounter_rules.resolve_encounter(session, "stay")
    assert session.area_id == adventure.FIRST_ROOM_ID
    encounter_rules.enter_encounter(session, "room_exit")
    assert encounter_rules.resolve_encounter(session, adventure.EXIT_ROOM_CHOICE)
    assert session.area_id == adventure.DUNGEON_ENTRANCE_ID
    assert session.event_flags["first_room_entered"]
    enter_first_room(session)
    assert session.position == adventure.FIRST_ROOM_START
    assert session.facing == "north"


def test_master_fsm_exit_choice_returns_to_matte(monkeypatch):
    from dataclasses import replace

    world_map = adventure.FIRST_ROOM_MAP
    cell = world_map.cell_at(adventure.FIRST_ROOM_START)
    doorway = replace(cell.boundaries["south"], encounter_id=None)
    opened = replace(cell, boundaries={**cell.boundaries, "south": doorway})
    cells = tuple(opened if other is cell else other for other in world_map.cells)
    monkeypatch.setattr(adventure, "FIRST_ROOM_MAP", replace(world_map, cells=cells))

    session = room_session()
    fsm = FsmStub(session)
    fsm.handle_exploration_exit()
    assert fsm.requests == []
    session.facing = "south"
    fsm.handle_exploration_exit()
    assert fsm.requests == ["MatteMenu"]
    assert session.area_id == adventure.DUNGEON_ENTRANCE_ID


def test_master_fsm_choice_handler_transitions_after_room_entry(monkeypatch):
    import adventure_fsm

    monkeypatch.setattr(adventure_fsm, "ensure_textures", lambda: None)
    session = GameSession(party_of())
    fsm = FsmStub(session)

    fsm.main_begin_adventuring()
    fsm._shown_encounter_id = session.active_encounter_id
    assert session.active_encounter_id == adventure.ENTRANCE_DOOR_ENCOUNTER_ID
    fsm.handle_encounter_choice(adventure.ENTER_ROOM_CHOICE)

    assert session.area_id == adventure.FIRST_ROOM_ID
    assert fsm.requests == ["Encounter", "Exploration"]


def test_master_fsm_does_not_transition_after_rejected_choice(monkeypatch):
    import adventure_fsm

    monkeypatch.setattr(adventure_fsm, "ensure_textures", lambda: None)
    session = GameSession(party_of())
    fsm = FsmStub(session)

    fsm.main_begin_adventuring()
    fsm._shown_encounter_id = session.active_encounter_id
    fsm.handle_encounter_choice("unsupported")

    assert session.area_id == adventure.DUNGEON_ENTRANCE_ID
    assert session.active_encounter_id == adventure.ENTRANCE_DOOR_ENCOUNTER_ID
    assert fsm.requests == ["Encounter"]


def test_master_fsm_resumes_exploration_when_adventuring_again(monkeypatch):
    import adventure_fsm

    session = room_session(party_of())
    calls = []
    monkeypatch.setattr(adventure_fsm, "ensure_textures", lambda: calls.append("textures"))
    fsm = FsmStub(session, calls)

    fsm.main_begin_adventuring()

    assert calls == ["textures", "Exploration"]


def test_matte_menu_generates_doorway_asset_before_display(monkeypatch):
    import adventure_fsm

    calls = []

    class PageStub:
        def __init__(self, base, ui, client, scene):
            calls.append(("page", scene))

        def display(self):
            calls.append("display")

    monkeypatch.setattr(adventure_fsm, "ensure_stone_doorway",
                        lambda: calls.append("doorway"))
    monkeypatch.setattr(adventure_fsm.matte_menu_page, "MatteMenu", PageStub)
    fsm = FsmStub(GameSession(Party()))

    fsm.enterMatteMenu()

    assert [item if isinstance(item, str) else item[0] for item in calls] == [
        "doorway", "page", "display",
    ]
