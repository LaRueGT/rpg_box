"""Matte, camp, and exploration panel geometry plus the shared debug buffer."""

import math

import pytest
from direct.showbase.ShowBase import ShowBase
from panda3d.core import loadPrcFileData

from client_support import connect, make_test_character, room_session
from model.party import Party
from tools.generate_textures import ensure_textures
from ui.gui import DEBUG_SNAP_PAD, GuiRoot, action_button_top


def _debug_text_bottom(base, label):
    text = label.component("text0")
    scale = text.getScale()
    scale_z = scale[1] if isinstance(scale, tuple) else float(scale.z)
    return label.getZ(base.render2d) + text.textNode.getBottom() * scale_z
from ui.pages.camp_page import CampPage
from ui.pages.exploration_page import ExplorationPage
from ui.pages.matte_menu_page import MatteMenu
from ui.pages.main_menu_page import MainMenu


GOLDEN = (1 + math.sqrt(5)) / 2


@pytest.fixture
def base_and_ui():
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    try:
        yield base, GuiRoot(base)
    finally:
        base.destroy()


def _panel_metrics(page, aspect):
    art_left, art_right, art_bottom, art_top = page.art_bounds
    party_left, party_right, party_bottom, party_top = page.party_bounds
    status_left, status_right, status_bottom, status_top = page.status_bounds
    story_left, story_right, story_bottom, story_top = page.story_bounds
    debug_left, debug_right, debug_bottom, debug_top = page.debug_bounds
    margin = 2 * aspect * MatteMenu.MARGIN_FRACTION
    return {
        "art": (art_left, art_right, art_bottom, art_top),
        "party": (party_left, party_right, party_bottom, party_top),
        "status": (status_left, status_right, status_bottom, status_top),
        "story": (story_left, story_right, story_bottom, story_top),
        "debug": (debug_left, debug_right, debug_bottom, debug_top),
        "margin_x": margin,
        "margin_z": margin,
        "art_width": art_right - art_left,
        "side_width": party_right - party_left,
        "art_height": art_top - art_bottom,
        "story_height": story_top - story_bottom,
        "party_height": party_top - party_bottom,
        "status_height": status_top - status_bottom,
    }


def test_matte_layout_uses_one_percent_margins_and_golden_panel_ratios():
    layout = MatteMenu.layout_for_aspect(16 / 9)
    page = type("Page", (), {})()
    page.art_bounds = layout["art_bounds"]
    page.party_bounds = layout["party_bounds"]
    page.status_bounds = layout["status_bounds"]
    page.story_bounds = layout["story_bounds"]
    page.debug_bounds = layout["debug_bounds"]
    metrics = _panel_metrics(page, 16 / 9)
    aspect = 16 / 9

    assert metrics["margin_x"] == pytest.approx(metrics["margin_z"])
    assert metrics["art"][0] == pytest.approx(-aspect + metrics["margin_x"])
    assert metrics["party"][1] == pytest.approx(aspect - metrics["margin_x"])
    assert metrics["art"][3] == pytest.approx(1.0 - metrics["margin_z"])
    assert 1.0 - metrics["art"][3] == pytest.approx(metrics["art"][0] + aspect)
    assert metrics["party"][0] - metrics["art"][1] == pytest.approx(metrics["margin_x"])
    assert metrics["art"][2] - metrics["story"][3] == pytest.approx(metrics["margin_z"])
    assert metrics["party"][2] - metrics["status"][3] == pytest.approx(metrics["margin_z"])
    prompt_x, _, prompt_z = layout["prompt_pos"]
    assert prompt_x == pytest.approx(
        metrics["story"][1] - MatteMenu.STORY_SCROLLBAR - 0.02
    )
    assert metrics["story"][2] < prompt_z < metrics["story"][3]
    assert prompt_x < metrics["debug"][0]
    assert metrics["story"][2] == pytest.approx(
        action_button_top(aspect) + metrics["margin_z"]
    )
    assert metrics["story"][1] == pytest.approx(metrics["art"][1])
    assert metrics["debug"][0] == pytest.approx(metrics["party"][0])
    assert metrics["debug"][2] == pytest.approx(metrics["story"][2])
    assert metrics["art_width"] / metrics["side_width"] == pytest.approx(GOLDEN, rel=0.01)
    assert metrics["art_height"] / metrics["story_height"] == pytest.approx(GOLDEN, rel=0.01)
    assert metrics["party_height"] / metrics["status_height"] == pytest.approx(
        GOLDEN, rel=0.01
    )
    old_art_width = 1.56
    assert metrics["art_width"] > old_art_width
    assert metrics["art_height"] > 0.98


@pytest.mark.parametrize("page_kind", ["matte", "camp", "exploration"])
def test_adventure_pages_share_the_tighter_matte_frames(base_and_ui, tmp_path, page_kind):
    base, ui = base_and_ui
    members = [make_test_character()]
    party = Party()
    party.members = members
    session = room_session(party)
    page = None
    try:
        if page_kind == "matte":
            page = MatteMenu(base, ui, connect(session), scene={"text": "A quiet hall."})
        elif page_kind == "camp":
            page = CampPage(base, ui, connect(session))
        else:
            page = ExplorationPage(
                base, ui, connect(session), texture_paths=ensure_textures(tmp_path)
            )
        page.display()
        aspect = ui.screen_bounds[1]
        metrics = _panel_metrics(page, aspect)
        assert tuple(page.art_frame["frameSize"]) == pytest.approx(page.art_bounds)
        assert tuple(page.party_frame["frameSize"]) == pytest.approx(page.party_bounds)
        assert tuple(page.status_frame["frameSize"]) == pytest.approx(page.status_bounds)
        assert tuple(page.story_frame["frameSize"]) == pytest.approx(page.story_bounds)
        assert tuple(page.debug_frame["frameSize"]) == pytest.approx(page.debug_bounds)
        assert metrics["art_width"] / metrics["side_width"] == pytest.approx(GOLDEN, rel=0.02)
        assert metrics["art"][0] == pytest.approx(-aspect + metrics["margin_x"])
        assert metrics["art"][3] == pytest.approx(1.0 - metrics["margin_x"])
        assert page.prompt.getX() == pytest.approx(
            page.story_bounds[1] - MatteMenu.STORY_SCROLLBAR - 0.02
        )
        assert page.story_bounds[2] < page.prompt.getZ() < page.story_bounds[3]
        assert page.prompt.getX() < page.debug_bounds[0]
        button_top = page.buttons.getZ() + page.buttons.button_frame_size[3]
        assert page.story_bounds[2] - button_top == pytest.approx(
            metrics["margin_x"], abs=1e-5
        )
        first = page.buttons._items[0]
        button_left = (
            page.buttons.getX() + first.getX() + first["frameSize"][0]
        )
        button_bottom = page.buttons.getZ() + first["frameSize"][2]
        assert button_left == pytest.approx(-aspect + metrics["margin_x"])
        assert button_bottom == pytest.approx(-1.0 + metrics["margin_x"])
    finally:
        if page is not None:
            page.destroy()


def test_debug_buffer_appends_and_prints_to_the_panel_only_in_test_mode(base_and_ui):
    base, ui = base_and_ui
    page = MatteMenu(base, ui, connect(), scene={"text": ""})
    try:
        page.display()
        ui.debug_log("hidden message")
        assert ui.debug_messages == ["hidden message"]
        assert page.debug_label["text"] == ""

        ui.test_mode = True
        page._refresh_debug_panel()
        assert page.debug_label["text"] == "hidden message"

        ui.debug_log("second line")
        assert ui.debug_messages == ["hidden message", "second line"]
        assert page.debug_label["text"] == "hidden message\nsecond line"
        base.graphicsEngine.renderFrame()
        frame_bottom = (
            page.debug_frame.getZ(base.render2d) + page.debug_frame["frameSize"][2]
        )
        assert _debug_text_bottom(base, page.debug_label) == pytest.approx(
            frame_bottom + DEBUG_SNAP_PAD, abs=0.01
        )
        for index in range(24):
            ui.debug_log(f"matte overflow {index} keeps wrapping across the panel")
        base.graphicsEngine.renderFrame()
        assert _debug_text_bottom(base, page.debug_label) == pytest.approx(
            frame_bottom + DEBUG_SNAP_PAD, abs=0.01
        )
        page.destroy()
        ui.debug_log("after destroy")
        assert ui.debug_messages[-1] == "after destroy"
    finally:
        page.destroy()


def test_main_menu_debug_prints_go_to_the_shared_buffer(base_and_ui):
    base, ui = base_and_ui
    menu = MainMenu(base, ui, connect(), enable_test_pages=True)
    try:
        menu.handle_create_button()
        menu.handle_save_button()
        assert ui.debug_messages == [
            "create button pressed",
            "save button pressed",
        ]
    finally:
        menu.ignoreAll()
