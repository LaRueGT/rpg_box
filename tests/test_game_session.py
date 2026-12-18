"""Tests for adventure session state and the first scene transition."""

from types import SimpleNamespace

from model.game_session import GameSession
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
    assert "stone room" in scene["pages"][0]["text"]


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
    import master_fsm
    from master_fsm import MasterFSM

    session = GameSession(Party())
    adventure.apply_choice(session, adventure.ENTER_ROOM_CHOICE)
    calls = []
    monkeypatch.setattr(master_fsm, "ensure_textures", lambda: calls.append("textures"))
    fsm = SimpleNamespace(
        adventure_party=SimpleNamespace(members=[object()]),
        game_session=session,
        request=calls.append,
    )

    MasterFSM.main_begin_adventuring(fsm)

    assert calls == ["textures", "Exploration"]


def test_matte_menu_generates_doorway_asset_before_display(monkeypatch):
    import master_fsm
    from master_fsm import MasterFSM

    calls = []

    class PageStub:
        def __init__(self, base, ui, session, scene):
            calls.append(("page", scene))

        def display(self):
            calls.append("display")

    monkeypatch.setattr(master_fsm, "ensure_stone_doorway",
                        lambda: calls.append("doorway"))
    monkeypatch.setattr(master_fsm.matte_menu_page, "MatteMenu", PageStub)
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