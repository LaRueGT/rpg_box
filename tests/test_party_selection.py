"""Party selection and in-adventure character sheet navigation."""

import pytest
from direct.showbase.MessengerGlobal import messenger
from direct.showbase.ShowBase import ShowBase
from panda3d.core import Point3, loadPrcFileData

from master_fsm import MasterFSM
from model.game_session import GameSession
from model.party import Party
from tools.generate_textures import ensure_textures
from ui.gui import GuiRoot
from ui.pages.combat_page import CombatPage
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


@pytest.mark.parametrize("exploration", [False, True])
def test_party_hp_wound_highlights(tmp_path, exploration):
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    try:
        ui = GuiRoot(base)
        member = MasterFSM._make_test_character()
        member.max_hp = 100
        party = Party()
        party.members = [member]
        session = GameSession(party)
        if exploration:
            page = ExplorationPage(base, ui, session, texture_paths=ensure_textures(tmp_path))
        else:
            page = MatteMenu(base, ui, session, scene={"text": ""})
        for hp, color, bold in [(51, (1, 1, 1, 1), False),
                                (50, (1, 1, 0, 1), True),
                                (26, (1, 1, 0, 1), True),
                                (25, (1, 0, 0, 1), True),
                                (0, (1, 0, 0, 1), True)]:
            member.damage_taken = member.max_hp - hp
            page._refresh_party_panel()
            label = page.party_hp_labels[0]
            assert label["text"].strip() == str(hp)
            node = label.component("text0").textNode
            assert tuple(node.getTextColor()) == pytest.approx(color)
            assert (node.getShadow().x > 0) == bold
        member.max_hp = 0
        page._refresh_party_panel()
        assert tuple(page.party_hp_labels[0].component("text0").textNode.getTextColor()) == (1, 1, 1, 1)
    finally:
        if page is not None:
            page.destroy()
        base.destroy()


def _assert_text_within_frame(frame, labels):
    left, right, bottom, top = frame["frameSize"]
    assert labels
    for label in labels:
        text = label.component("text0")
        assert text.getParent() == label.stateNodePath[0]
        x_min, x_max, z_min, z_max = label.getBounds()
        matrix = label.getMat(frame)
        for x in (x_min, x_max):
            for z in (z_min, z_max):
                point = matrix.xformPoint(Point3(x, 0, z))
                assert left - 0.001 <= point.x <= right + 0.001
                assert bottom - 0.001 <= point.z <= top + 0.001


@pytest.mark.parametrize("page_type", ["matte", "exploration", "combat"])
def test_party_and_status_text_remain_inside_responsive_panels(tmp_path, page_type):
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    try:
        ui = GuiRoot(base)
        members = [MasterFSM._make_test_character() for _ in range(10)]
        for index, member in enumerate(members):
            member.name = f"A very long adventurer name {index}"
        party = Party()
        party.members = members
        session = GameSession(party)
        textures = ensure_textures(tmp_path)
        if page_type == "matte":
            page = MatteMenu(base, ui, session, scene={"text": ""})
        elif page_type == "exploration":
            page = ExplorationPage(base, ui, session, texture_paths=textures)
        else:
            page = CombatPage(base, ui, session, scene={"text": ""}, texture_paths=textures)
        page.display()

        page.status_label["text"] = (
            "AREA  " + "A VERY LONG AREA NAME " * 8
            + "\nPOS   100000,-100000\nFACE  NORTH\nTIME  A VERY LONG TIME DESCRIPTION"
        )
        page.party_frame["frameSize"] = (-0.2, 0.5, 0.15, 0.55)
        page.party_frame.setPos(0.3, 0, -0.2)
        page.status_frame["frameSize"] = (-0.2, 0.4, -0.3, 0.15)
        page.status_frame.setPos(-0.4, 0, 0.25)
        base.taskMgr.step()

        assert tuple(page.party_content["frameSize"]) == tuple(page.party_frame["frameSize"])
        assert tuple(page.status_content["frameSize"]) == tuple(page.status_frame["frameSize"])
        _assert_text_within_frame(
            page.party_frame,
            page.party_labels + page.party_hp_labels + [
                page.widgets["party_heading"], page.widgets["hp_heading"],
            ],
        )
        _assert_text_within_frame(page.status_frame, [page.status_label])

        page._refresh_party_panel()
        heading = page.widgets["party_heading"]
        hp_heading = page.widgets["hp_heading"]
        assert page.party_labels[0].getX() == pytest.approx(heading.getX())
        assert page.party_labels[0].getZ() < heading.getZ()
        assert page.party_hp_labels[0].getX() == pytest.approx(hp_heading.getX())
        _assert_text_within_frame(page.party_frame, page.party_labels + page.party_hp_labels)

        page.party_frame["frameSize"] = (0, 0, 0, 0)
        base.taskMgr.step()
        assert page.party_content.isHidden()
        page.party_frame["frameSize"] = (-1, 1, -0.5, 0.5)
        base.taskMgr.step()
        assert not page.party_content.isHidden()
        _assert_text_within_frame(page.party_frame, page.party_labels + page.party_hp_labels)
        assert page.party_content.getScale().x <= 1

        party.members.clear()
        page._refresh_party_panel()
        page.status_label["text"] = "AREA  TEST\nPOS   1,2\nFACE  SOUTH\nTIME  12:00 PM"
        base.taskMgr.step()
        _assert_text_within_frame(page.party_frame, page.party_labels)
        _assert_text_within_frame(page.status_frame, [page.status_label])

        content_tasks = (
            page.party_content._fit_task_name,
            page.status_content._fit_task_name,
        )
        page.destroy()
        assert all(not base.taskMgr.hasTaskNamed(name) for name in content_tasks)
    finally:
        if page is not None:
            page.destroy()
        base.destroy()