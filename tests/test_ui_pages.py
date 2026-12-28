"""Offscreen coverage for XML-backed menu screens and their Python actions."""

import pytest
from direct.showbase.MessengerGlobal import messenger
from direct.showbase.ShowBase import ShowBase
from panda3d.core import loadPrcFileData

from model.character import Character
from model.party import Party
from ui.pages.item_management_page import ItemManagement
from ui.pages.narrative_page import Narrative
from ui.gui import GuiRoot
from ui.pages.cover_page import CoverMenu
from ui.pages.delete_character_page import DeleteCharacter
from ui.pages.main_menu_page import MainMenu
from ui.pages.party_assign_page import PartyAssign
from ui.pages.test_pages_page import TestPagesPage as PageTestingScreen


class CharacterStub:
    def __init__(self, name):
        self.name = name
        self.armor_class = 12
        self.current_hp = 8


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
    menu = MainMenu(base, ui, enable_test_pages=enable_test_pages)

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


def test_xml_menu_pages_preserve_dynamic_values_and_event_flows(base_and_ui, monkeypatch):
    base, ui = base_and_ui
    sent = []
    monkeypatch.setattr(messenger, "send", lambda event, args=None: sent.append((event, args)))
    first, second, third = (CharacterStub(name) for name in ("Ada", "Bram", "Cy"))

    cover = CoverMenu(base, ui)
    cover.display_cover_menu()
    assert cover.cover_label["text"].startswith("RPG Box v0")
    cover.widgets["play_button"]["command"]()
    assert sent[-1] == ("play_button_pressed", None)
    ui.clear_gui()
    cover.ignoreAll()

    menu = MainMenu(base, ui, [first, second, third])
    menu.display_main_menu()
    assert "(None selected)" in menu.cover_label["text"]
    menu.handle_play_button()
    assert "Assign at least one character" in menu.cover_label["text"]
    menu.party.members = [first]
    menu.update_party_display()
    assert "Ada" in menu.cover_label["text"]
    ui.clear_gui()
    menu.ignoreAll()

    party = Party()
    party.members = [first]
    assign = PartyAssign(base, ui, [first, second, third], party)
    assign.display_party_assign()
    assert assign.check_buttons[first]["indicatorValue"] is True
    assert assign.check_buttons[second]["text"] == "Bram"
    assign.check_buttons[second]["command"](True, *assign.check_buttons[second]["extraArgs"])
    assert assign.party_rules.is_selected(second)
    assign.handle_back()
    assert party.members == [first, second]
    assert sent[-1] == ("main_menu_requested", None)
    ui.clear_gui()
    assign.ignoreAll()

    deletion = DeleteCharacter(base, ui, [first, second, third], party)
    deletion.display_delete_characters()
    assert [character.name for character in deletion.available_characters] == ["Cy"]
    check_button = deletion.check_buttons[third]
    check_button["command"](True, *check_button["extraArgs"])
    assert deletion.selected_characters == {third}
    deletion.handle_delete()
    event, args = sent[-1]
    assert event == "delete_characters_requested"
    assert args == [[third]]
    ui.clear_gui()
    deletion.ignoreAll()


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
        assert [selector.widgets[f"tool_option_{index}.button"]["text"]
                for index in range(3)] == [
            "Regenerate Sounds", "Regenerate Textures", "Regenerate UI",
        ]
        assert selector.widgets["back_button"]["command"] == selector.handle_back
    finally:
        narrative.ignoreAll()
        selector.ignoreAll()
        ui.clear_gui()


def test_item_management_xml_templates_refresh_without_duplicate_widgets(base_and_ui):
    base, ui = base_and_ui
    page = ItemManagement(base, ui, [Character()])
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