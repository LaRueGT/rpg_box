"""Offscreen coverage for XML-backed menu screens and their Python actions."""

from pathlib import Path
import xml.etree.ElementTree as ET

import pytest
from direct.gui import DirectGuiGlobals as DGG
from direct.showbase.MessengerGlobal import messenger
from direct.showbase.ShowBase import ShowBase
from panda3d.core import loadPrcFileData

from client_support import connect, creation_client, party_of, room_session
from model.character import Character
from model.game_session import GameSession
from model.party import Party
from ui.pages.item_management_page import ItemManagement
from ui.pages.narrative_page import Narrative
from ui.gui import GuiRoot
from ui.layout import LayoutLoader, ui_layout_values
from ui.pages.cover_page import CoverMenu
from ui.pages.chargen_page import Chargen
from ui.pages.delete_character_page import DeleteCharacter
from ui.pages.main_menu_page import MainMenu
from ui.pages.party_assign_page import PartyAssign
from ui.pages.test_pages_page import TestPagesPage as PageTestingScreen


def _named(name):
    character = Character()
    character.name = name
    return character


@pytest.fixture
def base_and_ui():
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    try:
        yield base, GuiRoot(base)
    finally:
        base.destroy()


@pytest.mark.parametrize("enable_test_pages", (False, True))
def test_main_menu_grid_geometry_is_centered_and_spaced(base_and_ui, enable_test_pages):
    base, ui = base_and_ui
    menu = MainMenu(base, ui, connect(), enable_test_pages=enable_test_pages)

    menu.display_main_menu()
    try:
        grid = menu.button_frame
        left = menu.widgets["create_button"]
        right = menu.widgets["assign_party_button"]
        left_pos = left.getPos(grid)
        right_pos = right.getPos(grid)
        assert left_pos.x < 0 < right_pos.x
        assert (left_pos.x + right_pos.x) / 2 == pytest.approx(0, abs=1e-6)
        assert right_pos.x - left_pos.x == pytest.approx(0.65)
        assert tuple(left.guiItem.getFrame()) == pytest.approx((-7, 7, -1.35, 1.35))
        assert left.getHeight() == pytest.approx(2.7)

        row_positions = [menu.widgets[name].getZ(grid) for name in (
            "create_button", "delete_button", "modify_button", "view_button", "play_button",
        )]
        assert [row_positions[index] - row_positions[index + 1] for index in range(4)] == pytest.approx(
            [0.1415] * 4
        )
        if enable_test_pages:
            assert menu.test_pages_button.getX() == pytest.approx(right_pos.x)
            assert menu.test_pages_button.getZ() == pytest.approx(row_positions[-1])
    finally:
        menu.ignoreAll()
        ui.clear_gui()


def test_shared_action_bar_theme_styles_static_and_runtime_xml_actions(base_and_ui):
    base, ui = base_and_ui
    calls = []
    loader = LayoutLoader(
        object(), ui, values=ui_layout_values(ui),
        handlers={"run_action": lambda *args: calls.append(args)},
    )
    loader.values["static_args"] = ["static"]
    widgets = loader.load_xml("""
    <layout>
      <widget type="ActionBar" name="button_frame">
        <option name="parent" ref="base_frame" />
      </widget>
      <widget type="ActionButton" name="back_button">
        <option name="parent" ref="button_frame" />
        <option name="text" value="[B] Back" />
        <option name="command" callback="run_action" />
        <option name="extraArgs" ref="static_args" />
      </widget>
      <add parent="button_frame" child="back_button" />
    </layout>
    """)
    bar = widgets["button_frame"]
    static_button = widgets["back_button"]
    runtime = loader.instantiate_template(
        "action_button", "runtime_action",
        values={
            "action_bar_parent": bar,
            "button_text": "Runtime action",
            "button_command": lambda *args: calls.append(args),
            "button_args": ["dynamic"],
        },
    )["runtime_action.button"]

    assert static_button["text_font"] == ui.label_font
    assert runtime["text_font"] == ui.label_font
    for button in (static_button, runtime):
        assert button["text_scale"] == pytest.approx((ui.BUTTON, ui.BUTTON))
        assert tuple(button.component("text0").textNode.getTextColor()) == pytest.approx(ui.INK)
        assert tuple(button["frameColor"]) == pytest.approx((0.78, 0.58, 0.25, 0.92))
        assert button["relief"] == DGG.FLAT
        assert tuple(button["frameSize"]) == pytest.approx((-0.23, 0.23, -0.07, 0.07))
    assert runtime.getPos(bar).x - static_button.getPos(bar).x == pytest.approx(0.49)
    margin = 2 * ui.screen_bounds[1] * 0.01
    first_button_left = (
        bar.getX(ui.base_frame)
        + static_button.getX(bar)
        + static_button["frameSize"][0]
    )
    button_bottom = bar.getZ(ui.base_frame) + static_button["frameSize"][2]
    assert first_button_left == pytest.approx(-ui.screen_bounds[1] + margin)
    assert button_bottom == pytest.approx(-1.0 + margin)
    bar.update_aspect(2)
    first_button_left = (
        bar.getX(ui.base_frame)
        + static_button.getX(bar)
        + static_button["frameSize"][0]
    )
    assert first_button_left == pytest.approx(-2 + 0.04)
    bar.update_aspect(0.8)
    first_button_left = (
        bar.getX(ui.base_frame)
        + static_button.getX(bar)
        + static_button["frameSize"][0]
    )
    assert first_button_left == pytest.approx(-0.8 + 0.016)
    static_button["command"](*static_button["extraArgs"])
    runtime["command"](*runtime["extraArgs"])
    assert calls == [("static",), ("dynamic",)]
    bar.destroy()


def test_bottom_action_layouts_declare_content_without_local_styling():
    layouts = Path(__file__).resolve().parents[1] / "src" / "ui" / "layouts"
    pages = (
        "cover.xml", "party_assign.xml", "delete_character.xml",
        "character_sheet.xml", "chargen_first.xml", "chargen_second.xml",
        "item_management.xml", "matte_menu.xml", "combat_page.xml",
    )
    themed_options = {
        "scale", "text_font", "text_scale", "text_fg", "text3_fg",
        "frameColor", "frameSize", "relief", "pos",
    }
    for page in pages:
        root = ET.parse(layouts / page).getroot()
        assert any(widget.get("type") == "ActionBar" for widget in root.iter("widget"))
        for widget in root.iter("widget"):
            if widget.get("type") == "ActionButton":
                option_names = {option.get("name") for option in widget.findall("option")}
                assert themed_options.isdisjoint(option_names), page


def test_character_creation_actions_are_xml_bound_on_both_stages(base_and_ui):
    base, ui = base_and_ui
    first_page = Chargen(base, ui, connect())
    second_page = Chargen(base, ui, creation_client(), second_page=True)
    try:
        assert first_page.widgets["roll_stats_button"]["command"] == first_page.handle_roll_button
        assert first_page.widgets["next_button"]["command"] == first_page.handle_first_page_next
        assert first_page.widgets["cancel_button"]["command"] == first_page.handle_cancel_button
        assert second_page.widgets["done_button"]["command"] == second_page.handle_next_button
        assert second_page.widgets["reset_button"]["command"] == second_page.handle_reset_button
        assert second_page.widgets["cancel_button"]["command"] == second_page.handle_cancel_button
        assert first_page.button_frame.getPos(ui.base_frame) == second_page.button_frame.getPos(ui.base_frame)
        for page in (first_page, second_page):
            assert page.button_frame.getParent() == ui.base_frame
            assert all(button.getParent() == page.button_frame for button in page.button_frame._items)
    finally:
        first_page.ignoreAll()
        second_page.ignoreAll()
        ui.clear_gui()


def test_xml_menu_pages_preserve_dynamic_values_and_event_flows(base_and_ui, monkeypatch):
    base, ui = base_and_ui
    sent = []
    monkeypatch.setattr(messenger, "send", lambda event, args=None: sent.append((event, args)))
    first, second, third = (_named(name) for name in ("Ada", "Bram", "Cy"))

    cover = CoverMenu(base, ui)
    cover.display_cover_menu()
    assert cover.cover_label["text"].startswith("RPG Box v0")
    cover.widgets["play_button"]["command"]()
    assert sent[-1] == ("play_button_pressed", None)
    ui.clear_gui()
    cover.ignoreAll()

    roster = [first, second, third]
    party = Party()
    client = connect(GameSession(party), roster)
    first_id, second_id, third_id = (member.id for member in client.state.roster)

    menu = MainMenu(base, ui, client)
    menu.display_main_menu()
    assert "(None selected)" in menu.cover_label["text"]
    menu.handle_play_button()
    assert "Assign at least one character" in menu.cover_label["text"]
    party.members = [first]
    client.refresh()
    menu.update_party_display()
    assert "Ada" in menu.cover_label["text"]
    menu.handle_quit_button()
    assert sent[-1] == ("main_finished", None)
    ui.clear_gui()
    menu.ignoreAll()

    assign = PartyAssign(base, ui, client)
    assign.display_party_assign()
    assert assign.check_buttons[first_id]["indicatorValue"] is True
    assert assign.check_buttons[second_id]["text"] == "Bram"
    assign.check_buttons[second_id]["command"](True, *assign.check_buttons[second_id]["extraArgs"])
    assert assign.is_selected(second_id)
    assert party.members == [first]
    assign.handle_back()
    assert party.members == [first, second]
    assert sent[-1] == ("main_menu_requested", None)
    ui.clear_gui()
    assign.ignoreAll()

    deletion = DeleteCharacter(base, ui, client)
    deletion.display_delete_characters()
    assert [character.name for character in deletion.available_characters] == ["Cy"]
    check_button = deletion.check_buttons[third_id]
    check_button["command"](True, *check_button["extraArgs"])
    assert deletion.selected_ids == {third_id}
    sent.clear()
    deletion.handle_delete()
    assert sent[-1] == ("main_menu_requested", None)
    assert roster == [first, second]
    ui.clear_gui()
    deletion.ignoreAll()


def test_party_assign_refuses_more_than_the_server_limit(base_and_ui):
    base, ui = base_and_ui
    client = connect(characters=[Character() for _ in range(9)])
    assign = PartyAssign(base, ui, client)
    assign.display_party_assign()
    ids = [member.id for member in client.state.roster]
    for char_id in ids:
        assign.handle_check(True, char_id)
    assert assign.selected_ids == set(ids[:8])
    assert not assign.check_buttons[ids[8]]["indicatorValue"]
    ui.clear_gui()
    assign.ignoreAll()


def test_narrative_and_test_page_selector_use_xml_layouts(base_and_ui):
    base, ui = base_and_ui
    narrative = Narrative(base, ui)
    selector = PageTestingScreen(base, ui)
    try:
        assert narrative.widgets["art_frame"].getParent() == ui.base_frame
        assert narrative.widgets["text_frame"].getParent() == ui.base_frame
        narrative.label.setText("Text stays supplied by Python")
        assert narrative.label["text"] == "Text stays supplied by Python"

        options = [selector.widgets[f"page_option_{index}.button"]
                   for index in range(len(selector.PAGE_OPTIONS))]
        assert [button["extraArgs"][0] for button in options] == [
            state for _, state in selector.PAGE_OPTIONS
        ]
        tools = [selector.widgets[f"tool_option_{index}.button"] for index in range(3)]
        assert [button["text"] for button in tools] == [
            "Regenerate Sounds", "Regenerate Textures", "Regenerate UI",
        ]
        grid = selector.widgets["button_grid"]
        buttons = options + tools
        assert grid["numColumns"] == 4
        assert grid["numRows"] == 4
        positions = [button.getPos(grid) for button in buttons]
        column_positions = [positions[index].x for index in range(4)]
        row_positions = [positions[row * 4].z for row in range(4)]
        assert [column_positions[index + 1] - column_positions[index]
                for index in range(3)] == pytest.approx([0.514] * 3)
        assert [row_positions[index] - row_positions[index + 1]
                for index in range(3)] == pytest.approx([0.204] * 3)
        for index, button in enumerate(buttons):
            assert button.getX(grid) == pytest.approx(column_positions[index % 4])
            assert button.getZ(grid) == pytest.approx(row_positions[index // 4])
            frame = tuple(button.guiItem.getFrame())
            scale = button.getScale().getX()
            assert frame == pytest.approx((-4.4, 4.4, -1.8, 1.0))
            assert scale == pytest.approx(0.055)
            left = button.getX(grid) + frame[0] * scale
            right = button.getX(grid) + frame[1] * scale
            bottom = button.getZ(grid) + frame[2] * scale
            top = button.getZ(grid) + frame[3] * scale
            assert -1.08 < left < right < 1.08
            assert -0.78 < bottom < top < 0.78
            assert button["text_wordwrap"] == pytest.approx(8.2)
            text_bounds = button.component("text0").getTightBounds()
            text_left = button.getX(grid) + text_bounds[0].x * scale
            text_right = button.getX(grid) + text_bounds[1].x * scale
            text_bottom = button.getZ(grid) + text_bounds[0].z * scale
            text_top = button.getZ(grid) + text_bounds[1].z * scale
            assert frame[0] <= text_bounds[0].x <= text_bounds[1].x <= frame[1]
            assert frame[2] <= text_bounds[0].z <= text_bounds[1].z <= frame[3]
            assert -1.08 < text_left < text_right < 1.08
            assert -0.78 < text_bottom < text_top < 0.78
        assert [button["command"] for button in options] == [selector.select_page] * len(options)
        assert [button["command"] for button in tools] == [
            selector.regenerate_sounds,
            selector.regenerate_textures,
            selector.regenerate_ui,
        ]
        assert selector.widgets["back_button"].getScale().getX() == pytest.approx(0.05)
        assert selector.widgets["back_button"]["command"] == selector.handle_back
    finally:
        narrative.ignoreAll()
        selector.ignoreAll()
        ui.clear_gui()


def test_item_management_xml_templates_refresh_without_duplicate_widgets(base_and_ui):
    base, ui = base_and_ui
    page = ItemManagement(base, ui, connect(room_session(party_of())))
    try:
        page.display()
        first_instances = tuple(page._template_instances)
        first_button_count = len(page.buttons._items)
        first_content_count = len(page.content.getChildren())
        assert first_button_count == 1
        assert first_content_count > 1

        page.refresh()
        assert len(page.buttons._items) == first_button_count
        assert len(page.content.getChildren()) == first_content_count
        assert not any(name.startswith(instance + ".")
                       for instance in first_instances for name in page.layout_loader.widgets)
        assert page._template_instances
    finally:
        page.ignoreAll()
        ui.clear_gui()