"""Encounter triggers, session state, and the exploration-to-scene loop."""

from dataclasses import replace
from unittest.mock import Mock

import pytest
from direct.showbase.MessengerGlobal import messenger
from direct.showbase.ShowBase import ShowBase
from panda3d.core import PNMImage, TextureStage, loadPrcFileData

from model.encounter import (
    Choice,
    Combat,
    Damage,
    DiceRoll,
    ItemReward,
    RollOutcome,
    SetFlag,
    Teleport,
)
from client_support import enter_first_room, make_test_character
from model.game_session import GameSession
from model.party import Party
from rules import adventure, dice, encounter_data, encounter_rules
from rules.encounters import shared
from ui import drama_roll_dialog
from ui.drama_roll_dialog import DramaRollDialog, face_uv_range


def test_test_encounter_triggers_once_per_session():
    session = enter_first_room(GameSession(Party()))
    assert adventure.move_forward(session).moved
    result = adventure.move_forward(session)
    assert result.encounter_id == "test_guard"
    assert session.position == (2, 3)
    assert not adventure.move_forward(session).moved
    assert not encounter_rules.resolve_encounter(session, "wrong")
    assert encounter_rules.resolve_encounter(session, "resolve")
    assert session.position == (2, 3)
    session.facing = "south"
    assert adventure.move_forward(session).moved
    session.facing = "north"
    assert adventure.move_forward(session).encounter_id is None
    assert encounter_rules.enter_encounter(GameSession(Party()), "test_guard") is not None


def test_repeatable_and_chance_encounters(monkeypatch):
    test = replace(
        encounter_data.ENCOUNTERS["test_guard"], id="chance", once=False, chance=0.5
    )
    monkeypatch.setitem(encounter_data.ENCOUNTERS, test.id, test)
    session = GameSession(Party())
    assert encounter_rules.enter_encounter(session, "missing") is None
    assert encounter_rules.enter_encounter(session, "chance", lambda: 0.5) is None
    assert encounter_rules.enter_encounter(session, "chance", lambda: 0.49) == test
    assert encounter_rules.enter_encounter(session, "chance", lambda: 0) is None
    assert encounter_rules.resolve_encounter(session, "resolve")
    assert encounter_rules.enter_encounter(session, "chance", lambda: 0) == test
    with pytest.raises(ValueError):
        replace(test, chance=1.1)


def test_choice_roll_branches_and_invalid_ranges():
    damage = Damage("front", 3)
    reward = ItemReward("key", "front")
    roll = DiceRoll(
        6,
        (
            RollOutcome(2, 6, (damage,)),
            RollOutcome(7, 12, (reward,)),
        ),
        count=2,
    )
    choice = Choice("Try", "try", (SetFlag("tried"),), roll)
    assert shared.choice_effects(choice, lambda low, high: 1) == (
        SetFlag("tried"),
        damage,
    )
    assert shared.choice_effects(choice, lambda low, high: 6) == (
        SetFlag("tried"),
        reward,
    )
    with pytest.raises(ValueError):
        shared.choice_effects(choice, lambda low, high: 7)
    with pytest.raises(ValueError):
        DiceRoll(
            6, (RollOutcome(1, 3), RollOutcome(3, 6))
        )
    with pytest.raises(ValueError):
        DiceRoll(6, (RollOutcome(1, 5),))


def test_unimplemented_effect_does_not_partially_resolve(monkeypatch):
    choice = Choice(
        "Fight",
        "fight",
        (
            Teleport("elsewhere", (1, 1), "north"),
            Combat("ambush"),
        ),
    )
    definition = replace(
        encounter_data.ENCOUNTERS["test_guard"], id="ambush", choices=(choice,)
    )
    monkeypatch.setitem(encounter_data.ENCOUNTERS, definition.id, definition)
    session = GameSession(Party())
    encounter_rules.enter_encounter(session, "ambush")
    with pytest.raises(NotImplementedError):
        encounter_rules.resolve_encounter(session, "fight")
    assert session.area_id == "dungeon_entrance"
    assert session.active_encounter_id == "ambush"
    assert not session.completed_encounters


@pytest.mark.parametrize("facing, expected", [("east", "east"), (None, "south")])
def test_teleport_facing_and_legacy_default(monkeypatch, facing, expected):
    effect = Teleport("elsewhere", (3, 4), facing)
    choice = Choice("Go", "go", (effect,))
    definition = replace(
        encounter_data.ENCOUNTERS["test_guard"], id="portal", choices=(choice,)
    )
    monkeypatch.setitem(encounter_data.ENCOUNTERS, definition.id, definition)
    session = GameSession(Party(), facing="south")
    encounter_rules.enter_encounter(session, definition.id)
    assert encounter_rules.resolve_encounter(session, "go")
    assert (session.area_id, session.position, session.facing) == (
        "elsewhere",
        (3, 4),
        expected,
    )


def test_teleport_constructor_validates_facing():
    assert Teleport("elsewhere", (1, 2)).facing is None
    with pytest.raises(ValueError):
        Teleport("elsewhere", (1, 2), "up")


def test_door_encounter_is_loaded_from_map():
    boundary = adventure.FIRST_ROOM_MAP.boundary_at(adventure.FIRST_ROOM_START, "south")
    assert boundary.encounter_id == "room_exit"


def test_encounter_exploration_ui_round_trip():
    from master_fsm import MasterFSM

    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    fsm = None
    try:
        fsm = MasterFSM(base)
        fsm._game.session.party.members.append(make_test_character())
        enter_first_room(fsm._game.session)
        fsm.request("Exploration")
        messenger.send("w")
        messenger.send("w")
        assert fsm.state == "Encounter"
        assert fsm._game.session.position == (2, 3)
        messenger.send("escape")
        assert fsm.state == "Main"
        fsm.main_begin_adventuring()
        assert fsm.state == "Encounter"
        page = fsm.matte_menu_page
        assert page.story_label["text"] == "test encounter!"
        assert page._art_card is not None
        assert len(page.buttons._items) == 2
        assert page.buttons._items[0]["text"] == "View"
        button = page.buttons._items[1]
        assert button["text"] == "resolve"
        button["command"](*button["extraArgs"])
        assert fsm.state == "Exploration"
        assert fsm._game.session.position == (2, 3)
        assert fsm._game.session.facing == "north"
        assert "opens into a room" in fsm.exploration_page.story_label["text"]
        messenger.send("s")
        messenger.send("w")
        messenger.send("s")
        messenger.send("w")
        assert fsm.state == "Exploration"
        messenger.send("combat_test_requested")
        assert fsm.state == "Combat"
        combat_page = fsm.combat_page
        active = next(
            combatant for combatant in combat_page._combat.combatants
            if combatant.id == combat_page._combat.active_combatant_id
        )
        assert active.name in combat_page.member_label["text"]
        done = next(
            button for button in combat_page.buttons._items if button["text"] == "Done"
        )
        done["command"](*done["extraArgs"])
        assert fsm.state == "Exploration"
        assert fsm.combat_page is None
    finally:
        if fsm is not None:
            fsm.request("Off")
        base.destroy()


def test_drama_roll_dialog_locks_exploration_and_resumes_without_rerolling(
    monkeypatch,
):
    from master_fsm import MasterFSM

    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    ensure_assets = Mock(wraps=drama_roll_dialog.generate_assets)
    monkeypatch.setattr(drama_roll_dialog, "generate_assets", ensure_assets)
    base = ShowBase()
    fsm = None
    try:
        fsm = MasterFSM(base)
        fsm._game.session.party.members.append(make_test_character())
        enter_first_room(fsm._game.session)
        fsm._game.session.position = (2, 15)
        fsm._game.session.facing = "north"
        fsm.request("Exploration")

        messenger.send("w")
        assert fsm.state == "Exploration"
        assert fsm._game.session.position == (2, 16)
        exploration = fsm.exploration_page
        cell_size = adventure.FIRST_ROOM_MAP.cell_size_feet
        assert tuple(exploration._camera.getPos()) == pytest.approx(
            (cell_size / 2, 14.5 * cell_size, 1.65)
        )
        assert exploration._camera.getH() == pytest.approx(0)
        assert "POS   2,16" in exploration.status_label["text"]
        assert fsm._game.session.active_encounter_id == "test_coinflip"
        dialog = fsm.drama_roll_dialog
        assert dialog is not None
        ensure_assets.assert_called_with(missing_only=True)
        play_coin_ting = Mock()
        dialog.ui.play_coin_ting = play_coin_ting
        play_dice_roll = Mock()
        dialog.ui.play_dice_roll = play_dice_roll
        assert dialog.target_label["text"] == "Target: Roll above 1"
        assert dialog.roll_button.isHidden() is False
        assert dialog.continue_button.isHidden()

        base.graphicsEngine.renderFrame()
        screenshot = PNMImage()
        assert base.win.getScreenshot(screenshot)
        aspect = base.getAspectRatio()
        panel_pixel = screenshot.getXel(
            screenshot.getXSize() // 2, screenshot.getYSize() // 2
        )
        button_x = round(((-0.27 / aspect) + 1) * screenshot.getXSize() / 2)
        continue_x = round(((0.27 / aspect) + 1) * screenshot.getXSize() / 2)
        button_y = round(((1 + 0.47) * screenshot.getYSize() / 2))
        button_pixel = tuple(screenshot.getXel(button_x, button_y))
        continue_pixel = tuple(screenshot.getXel(continue_x, button_y))
        assert min(panel_pixel) > 0.45
        assert max(button_pixel) > 0.5
        assert button_pixel != continue_pixel

        messenger.send("w")
        messenger.send("a")
        messenger.send("escape")
        assert fsm.state == "Exploration"
        assert fsm._game.session.position == (2, 16)
        assert fsm._game.session.facing == "north"

        dialog.roll_button["command"](*dialog.roll_button["extraArgs"])
        result = fsm._game.session.drama_roll_result
        assert result is not None
        play_coin_ting.assert_called_once()
        play_dice_roll.assert_not_called()
        expected = "SUCCESS" if result.success else "FAILURE"
        assert dialog.outcome_label["text"] == expected
        assert dialog.roll_button.isHidden()
        assert not dialog.continue_button.isHidden()
        base.graphicsEngine.renderFrame()
        result_screenshot = PNMImage()
        assert base.win.getScreenshot(result_screenshot)
        hidden_button_pixel = tuple(result_screenshot.getXel(button_x, button_y))
        shown_continue_pixel = tuple(result_screenshot.getXel(continue_x, button_y))
        assert (
            max(
                abs(before - after)
                for before, after in zip(button_pixel, hidden_button_pixel)
            )
            > 0.05
        )
        assert (
            max(
                abs(before - after)
                for before, after in zip(continue_pixel, shown_continue_pixel)
            )
            > 0.05
        )
        dialog.roll_button["command"](*dialog.roll_button["extraArgs"])
        assert fsm._game.session.drama_roll_result is result
        play_coin_ting.assert_called_once()
        play_dice_roll.assert_not_called()

        fsm.request("Main")
        assert fsm.drama_roll_dialog is None
        assert fsm._game.session.drama_roll_result is result
        fsm.main_begin_adventuring()
        assert fsm.state == "Exploration"
        dialog = fsm.drama_roll_dialog
        assert (dialog.result.value, dialog.result.success) == (result.value, result.success)
        assert dialog.roll_button.isHidden()
        dialog.roll_button["command"](*dialog.roll_button["extraArgs"])
        assert fsm._game.session.drama_roll_result is result

        dialog.continue_button["command"](*dialog.continue_button["extraArgs"])
        assert fsm.drama_roll_dialog is None
        assert fsm._game.session.active_encounter_id is None
        assert fsm._game.session.drama_roll_result is None
        story = fsm.exploration_page.story_label["text"]
        assert ("Success" if result.success else "Failure") in story
        assert "Heads" in story or "Tails" in story

        messenger.send("a")
        messenger.send("w")
        assert fsm._game.session.position == (1, 16)
        exploration = fsm.exploration_page
        assert tuple(exploration._camera.getPos()) == pytest.approx(
            (-cell_size / 2, 14.5 * cell_size, 1.65)
        )
        assert exploration._camera.getH() == pytest.approx(90)
        assert "POS   1,16" in exploration.status_label["text"]
        assert fsm._game.session.active_encounter_id == "test_d4"
        assert fsm.drama_roll_dialog is not None
    finally:
        if fsm is not None:
            fsm.request("Off")
        base.destroy()


def test_drama_roll_dialog_can_overlay_a_matte_encounter():
    from master_fsm import MasterFSM

    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    fsm = None
    try:
        fsm = MasterFSM(base)
        fsm._game.session.party.members.append(make_test_character())
        encounter_rules.enter_encounter(fsm._game.session, "test_d4")
        fsm.main_begin_adventuring()

        assert fsm.state == "Encounter"
        assert fsm.matte_menu_page._modal_active
        dialog = fsm.drama_roll_dialog
        assert dialog is not None
        dialog.roll_button["command"](*dialog.roll_button["extraArgs"])
        result = fsm._game.session.drama_roll_result
        assert result is not None
        u0, u1, v0, v1 = face_uv_range("d4", result.value)
        stage = TextureStage.getDefault()
        assert tuple(dialog.image.getTexScale(stage)) == pytest.approx(
            (u1 - u0, v1 - v0)
        )
        assert tuple(dialog.image.getTexOffset(stage)) == pytest.approx((u0, v0))
        restored = DramaRollDialog(
            base,
            fsm.ui,
            encounter_data.ENCOUNTERS["test_d4"],
            lambda: result,
            lambda: None,
            result=result,
        )
        assert restored.roll_button.isHidden()
        assert not restored.continue_button.isHidden()
        assert tuple(restored.image.getTexScale(stage)) == pytest.approx(
            (u1 - u0, v1 - v0)
        )
        assert tuple(restored.image.getTexOffset(stage)) == pytest.approx((u0, v0))
        restored.destroy()
        dialog.continue_button["command"](*dialog.continue_button["extraArgs"])

        assert fsm.state == "MatteMenu"
        assert fsm._game.session.active_encounter_id is None
        assert (
            "Success" if result.success else "Failure"
        ) in fsm.matte_menu_page.story_label["text"]
        assert not fsm.matte_menu_page._modal_active
    finally:
        if fsm is not None:
            fsm.request("Off")
        base.destroy()


def test_rocks_damage_visible_during_and_after_encounter(monkeypatch):
    from master_fsm import MasterFSM

    rolls = iter((1, 4))
    monkeypatch.setattr(dice, "default_roll_die", lambda low, high: next(rolls))
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    fsm = None
    try:
        fsm = MasterFSM(base)
        member = make_test_character()
        fsm._game.session.party.members.append(member)
        enter_first_room(fsm._game.session)
        fsm._game.session.position = (2, 8)
        fsm.request("Exploration")
        assert fsm.exploration_page.party_hp_labels[0]["text"] == "8"
        messenger.send("w")
        assert fsm.state == "Encounter"
        assert member.current_hp == 4
        assert fsm.matte_menu_page.party_hp_labels[0]["text"] == "4"
        assert "paralysis/petrify save 1" in fsm.matte_menu_page.story_label["text"]
        assert "takes 4 damage" in fsm.matte_menu_page.story_label["text"]
        assert encounter_rules.resolve_encounter(fsm._game.session, "resolve")
        fsm.request("Exploration")
        assert fsm.exploration_page.party_hp_labels[0]["text"] == "4"
        assert fsm._game.session.party.members[0] is member
    finally:
        if fsm is not None:
            fsm.request("Off")
        base.destroy()
