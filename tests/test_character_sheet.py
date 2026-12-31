"""Character sheet layout and selection."""

import pytest
from direct.showbase.ShowBase import ShowBase
from panda3d.core import loadPrcFileData

from client_support import connect, make_test_character
from ui.gui import GuiRoot
from ui.pages.character_sheet_page import CharacterSheet


def test_character_sheet_selection_and_actions():
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    try:
        ui = GuiRoot(base)
        characters = [make_test_character() for _ in range(8)]
        characters[0].name = characters[7].name = "Same name"
        sheet = CharacterSheet(base, ui, connect(characters=characters))
        sheet.display_character_sheet()
        assert sheet.button_frame.getParent() == ui.base_frame
        assert len(sheet.button_frame._items) == 2
        assert len(sheet.character_picker["items"]) == 8
        sheet.character_picker.set(7)
        assert sheet.selected_character is sheet.characters[7]
        assert sheet.title_label["text"] == "Same name"
        assert "HP:" in sheet.combat_label["text"]
        assert "Movement:" in sheet.money_label["text"]
        characters[7].name = "A very long character name " * 8
        sheet.refresh_sheet()
        title = sheet.title_label
        assert title.component("text0").textNode.getWidth() * title["text_scale"][0] <= 1.52
        sheet.ignoreAll()
    finally:
        base.destroy()


def test_empty_character_sheet():
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    try:
        sheet = CharacterSheet(base, GuiRoot(base), connect(), allow_items=False)
        sheet.display_character_sheet()
        assert "No characters" in sheet.combat_label["text"]
        assert len(sheet.button_frame._items) == 2
        assert sheet.items_button.isHidden()
        sheet.ignoreAll()
    finally:
        base.destroy()


def test_character_sheet_hp_wound_highlights():
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    try:
        ui = GuiRoot(base)
        member = make_test_character()
        member.max_hp = 100
        sheet = CharacterSheet(base, ui, connect(characters=[member]))
        sheet.display_character_sheet()
        for hp, color, wounded in [(51, ui.INK, False), (50, (1, 1, 0, 1), True),
                                   (26, (1, 1, 0, 1), True), (25, (1, 0, 0, 1), True),
                                   (0, (1, 0, 0, 1), True), (100, ui.INK, False)]:
            member.damage_taken = member.max_hp - hp
            sheet.refresh_sheet()
            assert sheet.hp_label["text"] == str(hp)
            node = sheet.hp_label.component("text0").textNode
            assert tuple(node.getTextColor()) == pytest.approx(color)
            assert (node.getShadow().x > 0) == wounded
            assert sheet.hp_outline.isHidden() != wounded
        member.max_hp = 0
        sheet.refresh_sheet()
        assert tuple(sheet.hp_label.component("text0").textNode.getTextColor()) == pytest.approx(ui.INK)
        sheet.ignoreAll()
    finally:
        base.destroy()