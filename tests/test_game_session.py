"""Tests for adventure session state and the first scene transition."""

from types import SimpleNamespace

from model.character import Character
from model.game_session import GameSession
from model.item import Item
from model.party import Party
from rules import adventure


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


def test_legacy_room_entry_uses_map_start_facing(monkeypatch):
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
    adventure.apply_choice(session, adventure.ENTER_ROOM_CHOICE)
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
    session = GameSession(party)
    adventure.apply_choice(session, adventure.ENTER_ROOM_CHOICE)
    assert not adventure.move_forward(session).moved
    assert session.position == adventure.FIRST_ROOM_START
    assert session.elapsed_seconds == 0


def test_encounter_cell_advances_time_before_encounter():
    session = GameSession(Party())
    adventure.apply_choice(session, adventure.ENTER_ROOM_CHOICE)
    assert adventure.move_forward(session).moved
    result = adventure.move_forward(session)
    assert result.moved and result.encounter_id == "test_guard"
    assert session.elapsed_seconds == 100
    assert not adventure.move_forward(session).moved
    assert session.elapsed_seconds == 100


def test_matte_status_includes_session_time():
    from ui.pages.matte_menu_page import MatteMenu

    session = GameSession(Party(), elapsed_seconds=61)
    page = SimpleNamespace(session=session)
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
        page = MatteMenu(base, GuiRoot(base), GameSession(party), scene={"text": ""})
        character.damage_taken = 4
        page._refresh_party_panel()
        assert "Hero" in page.party_labels[0]["text"]
        assert page.party_labels[0]["text"].split()[-1] == "3"
        assert page.party_hp_labels[0]["text"] == "6"
    finally:
        if page is not None:
            page.destroy()
        base.destroy()


def test_enter_room_choice_updates_session_and_returns_room_scene():
    session = GameSession(Party())

    result = adventure.apply_choice(session, adventure.ENTER_ROOM_CHOICE)

    assert result.accepted is True
    assert session.area_id == adventure.FIRST_ROOM_ID
    assert session.position == adventure.FIRST_ROOM_START
    assert session.facing == "north"
    assert session.event_flags["first_room_entered"] is True
    assert result.scene == adventure.scene_for_session(session)
    assert result.scene["choices"] == []


def test_unknown_or_repeated_choice_does_not_change_session():
    session = GameSession(Party())
    original_state = (
        session.area_id,
        session.position,
        session.facing,
        session.event_flags.copy(),
    )

    unknown_result = adventure.apply_choice(session, "unrecognized")
    assert unknown_result.accepted is False
    assert unknown_result.scene is None
    assert (
        session.area_id,
        session.position,
        session.facing,
        session.event_flags,
    ) == original_state

    adventure.apply_choice(session, adventure.ENTER_ROOM_CHOICE)
    room_state = (
        session.area_id,
        session.position,
        session.facing,
        session.event_flags.copy(),
    )
    repeated_result = adventure.apply_choice(session, adventure.ENTER_ROOM_CHOICE)
    assert repeated_result.accepted is False
    assert (
        session.area_id,
        session.position,
        session.facing,
        session.event_flags,
    ) == room_state


def test_entering_adventure_again_shows_the_session_room():
    session = GameSession(Party())
    adventure.apply_choice(session, adventure.ENTER_ROOM_CHOICE)

    scene = adventure.scene_for_session(session)

    assert scene["choices"] == []
    assert "hallway" in scene["pages"][0]["text"]


def test_exit_and_reenter_room_preserves_visit_flag():
    session = GameSession(Party())
    assert not adventure.apply_choice(session, adventure.EXIT_ROOM_CHOICE).accepted
    adventure.apply_choice(session, adventure.ENTER_ROOM_CHOICE)
    result = adventure.apply_choice(session, adventure.EXIT_ROOM_CHOICE)
    assert result.accepted
    assert session.area_id == adventure.DUNGEON_ENTRANCE_ID
    assert result.scene == adventure.scene_for_session(session)
    assert session.event_flags["first_room_entered"]
    assert adventure.apply_choice(session, adventure.ENTER_ROOM_CHOICE).accepted
    assert session.position == adventure.FIRST_ROOM_START
    assert session.facing == "north"


def test_master_fsm_exit_choice_returns_to_matte():
    from master_fsm import MasterFSM

    session = GameSession(Party())
    adventure.apply_choice(session, adventure.ENTER_ROOM_CHOICE)
    requested = []
    fsm = SimpleNamespace(game_session=session, request=requested.append)
    MasterFSM.handle_exploration_choice(fsm, adventure.EXIT_ROOM_CHOICE)
    assert requested == ["MatteMenu"]
    assert session.area_id == adventure.DUNGEON_ENTRANCE_ID


def test_master_fsm_choice_handler_transitions_after_room_entry():
    from master_fsm import MasterFSM

    session = GameSession(Party())

    class PageStub:
        scene = None

        def show_scene(self, scene):
            self.scene = scene

    page = PageStub()
    requested_states = []
    fsm = SimpleNamespace(game_session=session, matte_menu_page=page,
                          request=requested_states.append)

    MasterFSM.handle_matte_menu_choice(fsm, adventure.ENTER_ROOM_CHOICE)

    assert session.area_id == adventure.FIRST_ROOM_ID
    assert requested_states == ["Exploration"]
    assert page.scene is None


def test_master_fsm_does_not_transition_after_rejected_choice():
    from master_fsm import MasterFSM

    session = GameSession(Party())
    requested_states = []
    page = SimpleNamespace(scene=None, show_scene=lambda scene: setattr(page, "scene", scene))
    fsm = SimpleNamespace(game_session=session, matte_menu_page=page,
                          request=requested_states.append)

    MasterFSM.handle_matte_menu_choice(fsm, "unsupported")

    assert session.area_id == adventure.DUNGEON_ENTRANCE_ID
    assert requested_states == []
    assert page.scene is None


def test_master_fsm_resumes_exploration_when_adventuring_again(monkeypatch):
    import adventure_fsm
    from master_fsm import MasterFSM

    session = GameSession(Party())
    adventure.apply_choice(session, adventure.ENTER_ROOM_CHOICE)
    calls = []
    monkeypatch.setattr(adventure_fsm, "ensure_textures", lambda: calls.append("textures"))
    fsm = SimpleNamespace(
        adventure_party=SimpleNamespace(members=[object()]),
        game_session=session,
        request=calls.append,
    )

    MasterFSM.main_begin_adventuring(fsm)

    assert calls == ["textures", "Exploration"]


def test_matte_menu_generates_doorway_asset_before_display(monkeypatch):
    import adventure_fsm
    from master_fsm import MasterFSM

    calls = []

    class PageStub:
        def __init__(self, base, ui, session, scene):
            calls.append(("page", scene))

        def display(self):
            calls.append("display")

    monkeypatch.setattr(adventure_fsm, "ensure_stone_doorway",
                        lambda: calls.append("doorway"))
    monkeypatch.setattr(adventure_fsm.matte_menu_page, "MatteMenu", PageStub)
    fsm = SimpleNamespace(
        accept=lambda event, handler: None,
        handle_party_done=lambda: None,
        handle_matte_menu_choice=lambda choice: None,
        base_window=object(),
        ui=object(),
        game_session=GameSession(Party()),
    )

    MasterFSM.enterMatteMenu(fsm)

    assert [item if isinstance(item, str) else item[0] for item in calls] == [
        "doorway", "page", "display",
    ]
    assert calls[1][1]["pages"][0]["art"] == "assets/scenes/stone_doorway.png"