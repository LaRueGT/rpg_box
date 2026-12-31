"""Intro, cover, and narrative frames share the 1% content box above the action bar."""

import pytest
from direct.showbase.ShowBase import ShowBase
from panda3d.core import loadPrcFileData

from ui.gui import GuiRoot, action_button_top, content_bounds, screen_margin
from ui.pages.cover_page import CoverMenu
from ui.pages.narrative_page import Narrative
from ui.pages.slideshow import Slideshow


@pytest.fixture
def base_and_ui():
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    try:
        yield base, GuiRoot(base)
    finally:
        base.destroy()


def _assert_content_box(bounds, aspect):
    left, right, bottom, top = bounds
    margin = screen_margin(aspect)
    assert left == pytest.approx(-aspect + margin)
    assert right == pytest.approx(aspect - margin)
    assert top == pytest.approx(1.0 - margin)
    assert bottom == pytest.approx(action_button_top(aspect) + margin)
    assert 1.0 - top == pytest.approx(left + aspect)
    assert bottom - action_button_top(aspect) == pytest.approx(margin)


def test_content_bounds_use_one_percent_margins_and_reserve_the_action_bar():
    for aspect in (16 / 9, 4 / 3, 2.0):
        _assert_content_box(content_bounds(aspect), aspect)


def test_intro_slideshow_fills_the_reserved_content_box(base_and_ui):
    base, ui = base_and_ui
    frame = ui.make_full_page_frame()
    slideshow = Slideshow(base, frame)
    try:
        slideshow.display_intro_sequence()
        aspect = ui.screen_bounds[1]
        expected = content_bounds(aspect)
        assert tuple(frame["frameSize"]) == pytest.approx(expected)
        _assert_content_box(tuple(frame["frameSize"]), aspect)
        card_bounds = slideshow.card.getTightBounds()
        assert card_bounds[0].x == pytest.approx(expected[0], abs=1e-4)
        assert card_bounds[1].x == pytest.approx(expected[1], abs=1e-4)
        assert card_bounds[0].z == pytest.approx(expected[2], abs=1e-4)
        assert card_bounds[1].z == pytest.approx(expected[3], abs=1e-4)
    finally:
        slideshow.ignoreAll()
        base.taskMgr.remove("display_slides")
        ui.clear_gui()


def test_cover_panel_uses_content_bounds_and_clears_the_action_bar(base_and_ui):
    base, ui = base_and_ui
    cover = CoverMenu(base, ui)
    try:
        cover.display_cover_menu()
        aspect = ui.screen_bounds[1]
        bounds = tuple(cover.cover_label_frame["frameSize"])
        assert bounds == pytest.approx(content_bounds(aspect))
        _assert_content_box(bounds, aspect)
        button_top = (
            cover.button_frame.getZ() + cover.button_frame.button_frame_size[3]
        )
        assert bounds[2] - button_top == pytest.approx(screen_margin(aspect), abs=1e-5)
        first = cover.button_frame._items[0]
        button_left = (
            cover.button_frame.getX() + first.getX() + first["frameSize"][0]
        )
        assert button_left == pytest.approx(-aspect + screen_margin(aspect))
    finally:
        cover.ignoreAll()
        ui.clear_gui()


def test_narrative_layout_stretches_with_a_one_percent_gap_and_scrolls():
    layout = Narrative.layout_for_aspect(16 / 9)
    art = layout["narrative_art_bounds"]
    text = layout["narrative_text_bounds"]
    left, right, bottom, top = content_bounds(16 / 9)
    margin = screen_margin(16 / 9)

    assert art[0] == pytest.approx(left)
    assert art[1] == pytest.approx(right)
    assert art[3] == pytest.approx(top)
    assert text[0] == pytest.approx(left)
    assert text[1] == pytest.approx(right)
    assert text[2] == pytest.approx(bottom)
    assert art[2] - text[3] == pytest.approx(margin)
    assert art[1] - art[0] > 2.36
    assert art[3] - art[2] > 0.90
    assert text[3] - text[2] > 0.36


def test_narrative_page_uses_the_stretched_scrollable_frames(base_and_ui):
    base, ui = base_and_ui
    narrative = Narrative(base, ui)
    try:
        aspect = ui.screen_bounds[1]
        layout = Narrative.layout_for_aspect(aspect)
        assert tuple(narrative.art_frame["frameSize"]) == pytest.approx(
            layout["narrative_art_bounds"]
        )
        assert tuple(narrative.text_frame["frameSize"]) == pytest.approx(
            layout["narrative_text_bounds"]
        )
        art = layout["narrative_art_bounds"]
        text = layout["narrative_text_bounds"]
        assert art[2] - text[3] == pytest.approx(screen_margin(aspect))
        assert text[2] == pytest.approx(content_bounds(aspect)[2])
        assert text[2] - action_button_top(aspect) == pytest.approx(
            screen_margin(aspect)
        )

        narrative.display_dummy_narrative()
        card_bounds = narrative.card.getTightBounds()
        assert card_bounds[0].x == pytest.approx(art[0], abs=1e-4)
        assert card_bounds[1].x == pytest.approx(art[1], abs=1e-4)
        assert card_bounds[0].z == pytest.approx(art[2], abs=1e-4)
        assert card_bounds[1].z == pytest.approx(art[3], abs=1e-4)

        long_text = "\n".join(f"Narrative line {index}" for index in range(20))
        narrative._set_text(long_text)
        assert narrative.label["text"] == long_text
        assert narrative.text_frame["canvasSize"][2] < narrative.text_frame["frameSize"][2]
        assert narrative.label.getParent() == narrative.text_frame.getCanvas()
    finally:
        narrative.ignoreAll()
        base.taskMgr.remove("display_narrative")
        ui.clear_gui()
