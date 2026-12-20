"""Party selection and in-adventure character sheet navigation."""

import pytest
from direct.showbase.MessengerGlobal import messenger
from direct.showbase.ShowBase import ShowBase
from panda3d.core import loadPrcFileData

from master_fsm import MasterFSM
from model.game_session import GameSession
from model.party import Party
from tools.generate_textures import ensure_textures
from ui.gui import GuiRoot
from ui.pages.exploration_page import ExplorationPage
from ui.pages.matte_menu_page import MatteMenu


@pytest.mark.parametrize("exploration", [False, True])
def test_party_selection_and_sheet_return(tmp_path, exploration):
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    try:
        ui = GuiRoot(base)
        members = [MasterFSM._make_test_character() for _ in range(2)]
        members[0].name, members[1].name = "First", "Second"
        party = Party()
        party.members = members
        session = GameSession(party)
        if exploration:
            page = ExplorationPage(base, ui, session, texture_paths=ensure_textures(tmp_path))
        else:
            page = MatteMenu(base, ui, session, scene={"pages": [
                {"text": "First page"}, {"text": "Second page"}]})
        page.display()
        assert page.selected_member_index == 0
        assert tuple(page.party_labels[0].component("text0").textNode.getTextColor()) == (1, 1, 1, 1)
        messenger.send("arrow_down")
        messenger.send("arrow_down")
        assert page.selected_member_index == 1
        assert tuple(page.party_labels[1].component("text0").textNode.getTextColor()) == (1, 1, 1, 1)
        assert tuple(page.party_labels[0].component("text0").textNode.getTextColor()) == pytest.approx(ui.PAPER)
        assert page.party_labels[1].component("text0").textNode.getShadow().x > 0
        view = next(button for button in page.buttons._items if button["text"] == "View")
        view["command"](*view["extraArgs"])
        assert page._character_sheet.selected_character is members[1]
        messenger.send("arrow_up")
        assert page.selected_member_index == 1
        messenger.send("escape")
        assert page._character_sheet is None
        assert page.selected_member_index == 1
        messenger.send("arrow_up")
        assert page.selected_member_index == 0
        if not exploration:
            assert page.page_index == 0
            messenger.send("enter")
            assert page.page_index == 1
            assert any(button["text"] == "View" for button in page.buttons._items)
        else:
            page._show_search_choices()
            assert any(button["text"] == "View" for button in page.buttons._items)
    finally:
        if page is not None:
            page.destroy()
        base.destroy()


def test_empty_party_selection_is_safe():
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    try:
        page = MatteMenu(base, GuiRoot(base), GameSession(Party()), scene={"text": ""})
        page.display()
        messenger.send("arrow_up")
        messenger.send("arrow_down")
        page._view_member()
        assert page._character_sheet is None
        assert page.party_labels[0]["text"] == "(no party)"
    finally:
        if page is not None:
            page.destroy()
        base.destroy()