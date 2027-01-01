"""Tests for the optional page-testing workflow."""

from types import SimpleNamespace

import pytest
from direct.showbase.ShowBase import ShowBase
from panda3d.core import loadPrcFileData

import master_fsm
import ui_fsm
from client_support import complete_first_page
from local_game import LocalGame
from master_fsm import MasterFSM
from model.game_session import GameSession
from model.party import Party
from protocol import requests


class FakeTaskManager:
    def __init__(self):
        self.removed = []

    def remove(self, task_name):
        self.removed.append(task_name)


def test_asset_regeneration_actions_preserve_unrelated_files(tmp_path, monkeypatch):
    from ui.pages import test_pages_page as page_module

    monkeypatch.setattr(page_module, "ASSETS_DIR", tmp_path)
    calls = []
    for folder, generated in (
        ("textures", "gray_brick_1.png"),
        ("ui", "graph_sheet_chargen_1.png"),
    ):
        directory = tmp_path / folder
        directory.mkdir()
        (directory / generated).write_text("old")
        (directory / "keep.txt").write_text("keep")

    sound_dir = tmp_path / "sfx"
    sound_dir.mkdir()
    sound_names = [
        f"{kind}_{index}.wav"
        for kind in ("footstep", "button_click", "dice_roll", "coin_ting")
        for index in range(1, 5)
    ]
    for name in sound_names:
        (sound_dir / name).write_text("old")
    (sound_dir / "keep.txt").write_text("keep")

    def regenerate(name, filename):
        def run(directory):
            path = directory / filename
            assert not path.exists()
            path.write_text("new")
            calls.append(name)
            return {"gray_brick": [path]}

        return run

    def regenerate_sounds(directory):
        assert all(not (directory / name).exists() for name in sound_names)
        for name in sound_names:
            (directory / name).write_text("new")
        calls.append("sounds")

    monkeypatch.setattr(page_module, "generate_sounds", regenerate_sounds)
    monkeypatch.setattr(page_module, "generate_synth", lambda assets_dir: calls.append("synth"))
    monkeypatch.setattr(
        page_module, "ensure_textures", regenerate("textures", "gray_brick_1.png")
    )
    monkeypatch.setattr(
        page_module, "ensure_exit_doorway", lambda path: calls.append("doorway")
    )
    monkeypatch.setattr(
        page_module, "ensure_drawings", lambda directory: calls.append("drawings")
    )
    monkeypatch.setattr(
        page_module, "ensure_paper", regenerate("paper", "graph_sheet_chargen_1.png")
    )
    monkeypatch.setattr(
        page_module, "ensure_open_chest",
        regenerate("chest", "open_chest_item_management.png"),
    )
    page = SimpleNamespace(
        ui=SimpleNamespace(reload_sounds=lambda: calls.append("reload"))
    )

    page_module.TestPagesPage.regenerate_sounds(page)
    page_module.TestPagesPage.regenerate_textures(page)
    page_module.TestPagesPage.regenerate_ui(page)

    assert calls == ["sounds", "synth", "reload", "textures", "doorway", "drawings", "paper", "chest"]
    assert all((sound_dir / name).read_text() == "new" for name in sound_names)
    assert (sound_dir / "keep.txt").read_text() == "keep"
    for folder in ("sfx", "textures", "ui"):
        assert (tmp_path / folder / "keep.txt").read_text() == "keep"


def make_fsm():
    fsm = object.__new__(MasterFSM)
    fsm.base_window = SimpleNamespace(taskMgr=FakeTaskManager())
    fsm.ui = object()
    fsm.attach(LocalGame(GameSession(Party()), []))
    fsm.sign_in()
    fsm.chargen_screen = None
    fsm._test_page_active = False
    fsm._combat_return_state = None
    fsm.requests = []
    fsm.request = fsm.requests.append
    fsm.accepted = []
    fsm.accept = lambda event, handler: fsm.accepted.append((event, handler))
    fsm.ignored = []
    fsm.ignore = fsm.ignored.append
    return fsm


@pytest.mark.parametrize(
    ("enabled", "expected_state", "expected_assets"),
    [(False, "Intro", []), (True, "Main", ["drawings", "paper", "chest"])],
)
def test_startup_path_respects_test_flag_and_generates_sheet_assets(
    monkeypatch, enabled, expected_state, expected_assets
):
    calls = []
    monkeypatch.setattr(ui_fsm, "ENABLE_TEST_PAGES", enabled)
    monkeypatch.setattr(
        master_fsm.gui, "GuiRoot", lambda base, test_mode=False: object()
    )
    monkeypatch.setattr(ui_fsm, "ensure_drawings", lambda: calls.append("drawings"))
    monkeypatch.setattr(ui_fsm, "ensure_paper", lambda: calls.append("paper"))
    monkeypatch.setattr(ui_fsm, "ensure_open_chest", lambda: calls.append("chest"))
    monkeypatch.setattr(MasterFSM, "request", lambda self, state: calls.append(state))

    MasterFSM(object())

    assert calls == expected_assets + [expected_state]


@pytest.mark.parametrize("enabled", [False, True])
def test_main_menu_exposes_test_button_and_x_shortcut_only_when_enabled(
    monkeypatch, enabled
):
    from ui.pages import main_menu_page
    from ui.gui import GuiRoot

    accepted_events = []
    sent_events = []
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    monkeypatch.setattr(
        main_menu_page.MainMenu,
        "accept",
        lambda self, event, handler: accepted_events.append(event),
        raising=False,
    )
    monkeypatch.setattr(
        main_menu_page.messenger,
        "send",
        lambda event: sent_events.append(event),
    )
    try:
        menu = main_menu_page.MainMenu(base, GuiRoot(base), LocalGame().client_session.sign_in(), enable_test_pages=enabled)
        menu.display_main_menu()

        assert bool(menu.test_pages_button) is enabled
        assert ("x" in accepted_events) is enabled
        if enabled:
            menu.test_pages_button["command"]()
            assert sent_events == ["test_pages_requested"]
        else:
            assert sent_events == []
    finally:
        base.destroy()


def test_page_picker_lists_every_planned_screen():
    from ui.pages.test_pages_page import TestPagesPage

    assert [state for _, state in TestPagesPage.PAGE_OPTIONS] == [
        "Intro",
        "Cover",
        "Demo",
        "Main",
        "Chargen",
        "ChargenP2",
        "CharacterSheet",
        "Party",
        "DeleteCharacter",
        "ItemManagement",
        "MatteMenu",
        "Exploration",
        "Combat",
    ]


@pytest.mark.parametrize(
    ("target", "expected_state"),
    [
        ("Intro", "Intro"),
        ("Cover", "Cover"),
        ("Demo", "Demo"),
        ("Main", "Main"),
        ("Chargen", "Chargen"),
        ("ChargenP2", "ChargenP2"),
        ("CharacterSheet", "CharacterSheet"),
        ("Party", "Party"),
        ("DeleteCharacter", "DeleteCharacter"),
        ("ItemManagement", "ItemManagement"),
        ("MatteMenu", "MatteMenu"),
        ("Exploration", "Exploration"),
        ("Combat", "Combat"),
    ],
)
def test_selecting_a_page_starts_a_test_session_and_requests_its_state(
    monkeypatch, target, expected_state
):
    from rules import adventure

    monkeypatch.setattr(ui_fsm, "ENABLE_TEST_PAGES", True)
    fsm = make_fsm()

    MasterFSM.handle_test_page_selected(fsm, target)

    assert fsm.requests == [expected_state]
    assert fsm._test_page_active is True
    assert ("f10", fsm.return_to_test_pages) in fsm.accepted
    assert fsm._game.characters
    assert fsm._game.session.party.members
    if target == "ChargenP2":
        creation = fsm.client.send(requests.GetCreation()).creation
        assert creation is not None and creation.stage.value == "adjust"
    if target == "MatteMenu":
        assert fsm._game.session.area_id == adventure.DUNGEON_ENTRANCE_ID
    if target in ("Exploration", "Combat"):
        assert fsm._game.session.area_id == adventure.FIRST_ROOM_ID
        assert fsm._game.session.position == adventure.FIRST_ROOM_START
    if target == "Combat":
        assert fsm._combat_return_state == "TestPages"


def test_exploration_combat_request_returns_to_exploration():
    fsm = make_fsm()

    MasterFSM.handle_combat_test_requested(fsm)

    assert fsm.requests == ["Combat"]
    assert fsm._combat_return_state == "Exploration"


def test_test_session_uses_valid_sample_character_and_does_not_change_live_objects(
    monkeypatch,
):
    from model.character import Character
    from model.item import Item
    from model.pcclass import PCClass
    from model.race import Race

    monkeypatch.setattr(ui_fsm, "ENABLE_TEST_PAGES", True)
    fsm = make_fsm()
    original_characters = fsm._game.characters
    original_party = fsm._game.session.party
    original_session = fsm._game.session

    fsm._start_test_page_session()
    sample = fsm._game.characters[0]

    assert isinstance(sample, Character)
    assert sample.char_race is Race.Human
    assert sample.char_classes == [PCClass.Fighter]
    assert sample.max_hp > 0
    assert sample.strength >= 9
    assert sample.inventory.owner is sample
    assert any(isinstance(item, Item) for item in sample.inventory)
    assert sample.saving_throws["death_poison"] is not None
    assert fsm._game.session.party.members == [sample]
    assert any(
        character not in fsm._game.session.party.members
        for character in fsm._game.characters
    )
    assert fsm._game.characters is not original_characters
    assert fsm._game.session.party is not original_party
    assert fsm._game.session is not original_session

    sample.name = "Changed in test"
    fsm._restore_test_page_session()

    assert fsm._game.characters is original_characters
    assert fsm._game.session.party is original_party
    assert fsm._game.session is original_session
    assert fsm._game.characters == []
    assert fsm._game.session.party.members == []
    assert fsm._test_page_active is False


def test_f10_returns_to_picker_and_restores_original_state(monkeypatch):
    monkeypatch.setattr(ui_fsm, "ENABLE_TEST_PAGES", True)
    fsm = make_fsm()
    original_state = (
        fsm._game.characters,
        fsm._game.session.party,
        fsm._game.session,
    )
    fsm._start_test_page_session()
    fsm.requests.clear()

    MasterFSM.return_to_test_pages(fsm)

    assert fsm.requests == ["TestPages"]
    assert fsm.ignored == ["f10"]
    assert (
        fsm._game.characters,
        fsm._game.session.party,
        fsm._game.session,
    ) == original_state


def test_test_main_menu_button_restores_sandbox_before_opening_picker(monkeypatch):
    monkeypatch.setattr(ui_fsm, "ENABLE_TEST_PAGES", True)
    fsm = make_fsm()
    original_state = (
        fsm._game.characters,
        fsm._game.session.party,
        fsm._game.session,
    )
    fsm._start_test_page_session()
    fsm.requests.clear()

    MasterFSM.main_open_test_pages(fsm)

    assert fsm.requests == ["TestPages"]
    assert fsm.ignored == ["f10"]
    assert (
        fsm._game.characters,
        fsm._game.session.party,
        fsm._game.session,
    ) == original_state


def test_disabled_test_page_navigation_is_rejected(monkeypatch):
    monkeypatch.setattr(ui_fsm, "ENABLE_TEST_PAGES", False)
    fsm = make_fsm()

    MasterFSM.handle_test_page_selected(fsm, "Exploration")
    MasterFSM.main_open_test_pages(fsm)

    assert fsm.requests == []
    assert fsm._test_page_active is False
    assert fsm.accepted == []


@pytest.mark.parametrize("state", ["Exploration", "Combat"])
def test_exploration_test_page_builds_a_party_in_the_sandbox(monkeypatch, state):
    monkeypatch.setattr(ui_fsm, "ENABLE_TEST_PAGES", True)
    monkeypatch.setattr(ui_fsm, "ensure_textures", lambda: None)
    fsm = make_fsm()
    original_party = fsm._game.session.party
    fsm.handle_test_page_selected(state)
    party = fsm._game.session.party
    assert len(party.members) == 4
    assert len({id(member) for member in party.members}) == 4
    assert all(member.gold == 20 for member in party.members)
    assert len({member.armor_class for member in party.members}) == 4
    assert all(member.saving_throws["breath"] is not None for member in party.members)
    fsm._restore_test_page_session()
    assert fsm._game.session.party is original_party and not original_party.members


def test_all_page_destinations_render_and_return_in_offscreen_fsm(
    monkeypatch, tmp_path
):
    from panda3d.core import Filename, loadPrcFileData
    from direct.showbase.MessengerGlobal import messenger

    loadPrcFileData(
        "page-testing-test", "window-type offscreen\naudio-library-name null"
    )
    from direct.showbase.ShowBase import ShowBase
    from tools.generate_drawings import ensure_drawings
    from tools.generate_paper import ensure_paper
    from tools.generate_textures import ensure_textures
    from ui import gui
    import adventure_fsm
    from ui.pages import chargen_page, exploration_page, test_pages_page

    def asset_path(name):
        return str(Filename.fromOsSpecific(str(tmp_path / name)))

    monkeypatch.setattr(ui_fsm, "ENABLE_TEST_PAGES", True)
    monkeypatch.setattr(
        ui_fsm, "ensure_drawings", lambda: ensure_drawings(tmp_path / "ui")
    )
    monkeypatch.setattr(
        ui_fsm, "ensure_paper", lambda: ensure_paper(tmp_path / "ui")
    )
    monkeypatch.setattr(
        ui_fsm, "ensure_textures", lambda: ensure_textures(tmp_path / "textures")
    )
    monkeypatch.setattr(
        adventure_fsm, "ensure_textures", lambda: ensure_textures(tmp_path / "textures")
    )
    monkeypatch.setattr(gui, "asset_path", asset_path)
    monkeypatch.setattr(chargen_page, "asset_path", asset_path)
    monkeypatch.setattr(exploration_page, "asset_path", asset_path)
    requested_states = []
    request_state = MasterFSM.request

    def request_and_record(fsm, state, *args):
        requested_states.append(state)
        return request_state(fsm, state, *args)

    monkeypatch.setattr(MasterFSM, "request", request_and_record)

    base = ShowBase()
    fsm = None
    try:
        fsm = MasterFSM(base)
        assert requested_states[-1] == "Main"
        fsm.main_open_test_pages()
        assert requested_states[-1] == "TestPages"

        for _, state in test_pages_page.TestPagesPage.PAGE_OPTIONS:
            fsm.handle_test_page_selected(state)
            assert requested_states[-1] == state
            if state == "Main":
                messenger.send("x")
            elif state == "Exploration":
                session = fsm._game.session
                session_state = (
                    session.position,
                    session.facing,
                    session.elapsed_seconds,
                    session.active_encounter_id,
                )
                combat = next(
                    button
                    for button in fsm.exploration_page.buttons._items
                    if button["text"] == "Test Combat"
                )
                combat["command"](*combat["extraArgs"])
                assert requested_states[-1] == "Combat"
                done = next(
                    button
                    for button in fsm.combat_page.buttons._items
                    if button["text"] == "Done"
                )
                done["command"](*done["extraArgs"])
                assert requested_states[-1] == "Exploration"
                assert fsm._game.session is session
                assert (
                    session.position,
                    session.facing,
                    session.elapsed_seconds,
                    session.active_encounter_id,
                ) == session_state
                fsm.return_to_test_pages()
            elif state == "Combat":
                done = next(
                    button
                    for button in fsm.combat_page.buttons._items
                    if button["text"] == "Done"
                )
                done["command"](*done["extraArgs"])
            else:
                fsm.return_to_test_pages()
            assert requested_states[-1] == "TestPages"

        fsm.handle_test_page_selected("Chargen")
        fsm.chargen_screen.handle_first_page_next()
        assert requested_states[-1] == "Chargen"
        complete_first_page(fsm.chargen_screen)
        fsm.chargen_screen.handle_first_page_next()
        assert requested_states[-1] == "ChargenP2"
        fsm.return_to_test_pages()

        fsm.handle_test_pages_back()
        assert requested_states[-1] == "Main"
    finally:
        if fsm is not None:
            fsm.request("Off")
            fsm.ignoreAll()
        base.destroy()
