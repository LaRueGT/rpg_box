"""Character-creation paper placement plus the party and debug side panels."""

import pytest
from direct.showbase.ShowBase import ShowBase
from panda3d.core import loadPrcFileData

from client_support import connect, make_test_character, room_session
from model.party import Party
from ui.gui import DEBUG_SNAP_PAD, GuiRoot, action_button_top, content_bounds, screen_margin
from ui.pages.character_sheet_page import CharacterSheet
from ui.pages.chargen_page import Chargen
from ui.pages.item_management_page import ItemManagement
from ui.pages.paper_page import PaperPage


def _debug_text_bottom(base, label):
    text = label.component("text0")
    scale = text.getScale()
    scale_z = scale[1] if isinstance(scale, tuple) else float(scale.z)
    return label.getZ(base.render2d) + text.textNode.getBottom() * scale_z


@pytest.fixture
def base_and_ui():
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    try:
        yield base, GuiRoot(base)
    finally:
        base.destroy()


def test_chargen_layout_pins_the_paper_and_fills_the_right_column():
    for aspect in (16 / 9, 4 / 3):
        layout = PaperPage.layout_for_aspect(aspect)
        paper = layout["paper_bounds"]
        party = layout["party_bounds"]
        debug = layout["debug_bounds"]
        left, right, bottom, top = content_bounds(aspect)
        margin = screen_margin(aspect)

        assert paper[0] == pytest.approx(left)
        assert paper[3] == pytest.approx(top)
        assert paper[2] >= bottom - 1e-9
        assert party[0] == pytest.approx(paper[1] + margin)
        assert party[1] == pytest.approx(right)
        assert party[3] == pytest.approx(top)
        assert debug[0] == pytest.approx(party[0])
        assert debug[1] == pytest.approx(right)
        assert debug[2] == pytest.approx(bottom)
        assert party[2] - debug[3] == pytest.approx(margin)
        assert party[1] - party[0] >= PaperPage.MIN_SIDE_WIDTH - 1e-9
        assert debug[2] == pytest.approx(action_button_top(aspect) + margin)
        paper_width = paper[1] - paper[0]
        paper_height = paper[3] - paper[2]
        safe_width = PaperPage.PAPER_SAFE[1] - PaperPage.PAPER_SAFE[0]
        safe_height = PaperPage.PAPER_SAFE[3] - PaperPage.PAPER_SAFE[2]
        assert paper_width / paper_height == pytest.approx(safe_width / safe_height)


def test_chargen_pages_show_assigned_party_and_test_mode_debug(base_and_ui):
    base, ui = base_and_ui
    member = make_test_character()
    member.name = "Ada"
    party = Party()
    party.members = [member]
    client = connect(room_session(party))
    ui.test_mode = True
    ui.debug_log("chargen opened")
    first = Chargen(base, ui, client)
    try:
        first.display_first_page()
        aspect = ui.screen_bounds[1]
        layout = PaperPage.layout_for_aspect(aspect)
        paper_left, paper_right, paper_bottom, paper_top = layout["paper_bounds"]
        scale = first.screen_frame.getScale().getX()
        pos = first.screen_frame.getPos()
        safe_left, safe_right, safe_bottom, safe_top = PaperPage.PAPER_SAFE
        assert pos.x + safe_left * scale == pytest.approx(paper_left)
        assert pos.x + safe_right * scale == pytest.approx(paper_right)
        assert pos.z + safe_bottom * scale == pytest.approx(paper_bottom)
        assert pos.z + safe_top * scale == pytest.approx(paper_top)
        assert tuple(first.party_frame["frameSize"]) == pytest.approx(layout["party_bounds"])
        assert tuple(first.debug_frame["frameSize"]) == pytest.approx(layout["debug_bounds"])
        assert "Party Members" in first.party_label["text"]
        assert "Ada" in first.party_label["text"]
        assert first.debug_label["text"] == "chargen opened"
        ui.debug_log("rolled later")
        assert first.debug_label["text"] == "chargen opened\nrolled later"
        base.graphicsEngine.renderFrame()
        frame_bottom = (
            first.debug_frame.getZ(base.render2d) + first.debug_frame["frameSize"][2]
        )
        assert _debug_text_bottom(base, first.debug_label) == pytest.approx(
            frame_bottom + DEBUG_SNAP_PAD, abs=0.01
        )
        for index in range(28):
            ui.debug_log(f"paper overflow {index} keeps wrapping across the panel")
        base.graphicsEngine.renderFrame()
        assert _debug_text_bottom(base, first.debug_label) == pytest.approx(
            frame_bottom + DEBUG_SNAP_PAD, abs=0.01
        )
        first.destroy()
        ui.debug_log("after destroy")
        assert ui.debug_messages[-1] == "after destroy"
    finally:
        first.destroy()
        ui.clear_gui()


def test_character_sheet_and_items_use_the_selectable_paper_party_panel(base_and_ui):
    base, ui = base_and_ui
    first = make_test_character()
    second = make_test_character()
    first.name, second.name = "Ada", "Bram"
    party = Party()
    party.members = [first, second]
    client = connect(room_session(party), characters=[first, second])
    sheet = CharacterSheet(
        base, ui, client, selected_id=client.state.party[0].id, group="party"
    )
    items = ItemManagement(base, ui, client)
    try:
        sheet.display_character_sheet()
        items.display()
        layout = PaperPage.layout_for_aspect(ui.screen_bounds[1])
        for page, frame in ((sheet, sheet.page_frame), (items, items.page_frame)):
            scale = frame.getScale().getX()
            pos = frame.getPos()
            safe_left, safe_right, safe_bottom, safe_top = PaperPage.PAPER_SAFE
            paper_left, paper_right, paper_bottom, paper_top = layout["paper_bounds"]
            assert pos.x + safe_left * scale == pytest.approx(paper_left)
            assert pos.x + safe_right * scale == pytest.approx(paper_right)
            assert pos.z + safe_bottom * scale == pytest.approx(paper_bottom)
            assert pos.z + safe_top * scale == pytest.approx(paper_top)
            assert tuple(page.party_frame["frameSize"]) == pytest.approx(layout["party_bounds"])
            assert tuple(page.debug_frame["frameSize"]) == pytest.approx(layout["debug_bounds"])
            assert page.party_selectable
            assert [member.name for member in page.paper_party_members()] == ["Ada", "Bram"]
        assert sheet.title_label["text"] == "Ada"
        sheet._choose_paper_member(1)
        assert sheet.title_label["text"] == "Bram"
        assert items.selected_character.name == "Ada"
        items._choose_paper_member(1)
        assert items.selected_character.name == "Bram"
        assert "Bram" in items.title["text"]
        assert not any(
            "character" in button["text"].lower() for button in items.buttons._items
        )
        assert not any(
            child.getName() == "character_picker.picker"
            for child in sheet.page_frame.getChildren()
        )
    finally:
        sheet.destroy()
        items.destroy()
        ui.clear_gui()

