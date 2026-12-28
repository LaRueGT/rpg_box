from direct.showbase.ShowBase import ShowBase
from panda3d.core import Filename, TextNode, TransparencyAttrib, loadPrcFileData

from tools.generate_drawings import ensure_drawings
from tools.generate_paper import ensure_paper
from tools import generate_drawings, generate_paper
from ui import gui
from ui.pages.chargen_page import Chargen
from ui.pages import chargen_page
from model.character import Character
from master_fsm import MasterFSM
import master_fsm


def test_default_sheet_assets_create_ui_directory(tmp_path, monkeypatch):
    tool_file = tmp_path / "src" / "tools" / "generator.py"
    monkeypatch.setattr(generate_drawings, "__file__", str(tool_file))
    monkeypatch.setattr(generate_paper, "__file__", str(tool_file))
    directory = tmp_path / "assets" / "ui"

    drawings = ensure_drawings(variants=1)
    papers = ensure_paper(pages=("test",))

    assert all(path.parent == directory and path.is_file()
               for paths in drawings.values() for path in paths)
    assert papers["test"] == directory / "graph_sheet_test.png"
    assert papers["test"].is_file()


def test_generated_assets_are_preserved_and_missing_files_recreated(tmp_path):
    drawings = ensure_drawings(tmp_path)
    papers = ensure_paper(tmp_path)
    assert all(len(paths) == 5 for paths in drawings.values())
    assert set(papers) == {"chargen_1", "chargen_2", "character_sheet", "item_management"}
    existing = drawings["hand_box_empty"][0]
    existing.write_bytes(b"keep")
    missing = drawings["hand_radio_checked"][0]
    missing.unlink()
    ensure_drawings(tmp_path)
    ensure_paper(tmp_path)
    assert existing.read_bytes() == b"keep"
    assert missing.is_file()


def test_intro_generation_runs_once_even_if_intro_is_skipped(monkeypatch):
    calls = []
    monkeypatch.setattr(master_fsm, "ensure_drawings", lambda: calls.append("drawings"))
    monkeypatch.setattr(master_fsm, "ensure_paper", lambda: calls.append("paper"))
    fsm = object.__new__(MasterFSM)
    fsm._sheet_assets_ready = False
    fsm.request = lambda state: calls.append(state)
    fsm.handle_intro_done()
    fsm._ensure_sheet_assets()
    assert calls == ["drawings", "paper", "Cover"]


def test_character_controls_and_page_textures(tmp_path, monkeypatch):
    ensure_drawings(tmp_path / "ui")
    ensure_paper(tmp_path / "ui")
    path = lambda name: str(Filename.fromOsSpecific(str(tmp_path / name)))
    monkeypatch.setattr(gui, "asset_path", path)
    monkeypatch.setattr(chargen_page, "asset_path", path)
    loadPrcFileData("", "window-type none\naudio-library-name null")
    base = ShowBase()
    try:
        ui = gui.GuiRoot(base)
        first = Chargen(base, ui)
        first.display_first_page()
        radio1, radio2 = first.gender_buttons
        expected_headings = {
            "Roll Ability Scores", "Choose Race", "Choose Alignment",
            "Choose Gender", "Choose Classes (Max 3)",
        }
        assert set(first.heading_underlines) == expected_headings
        for title, underline in first.heading_underlines.items():
            assert not underline.isEmpty()
            metrics = TextNode(f"heading-{title}")
            metrics.setFont(ui.selection_font)
            metrics.setText(title)
            text_width = metrics.getWidth() * ui.BODY
            image_width = underline.getScale().getX() * 2
            assert abs(image_width - text_width / (232 / 256) * 1.04) < .001
            heading = first.heading_labels[title]
            heading_left = heading.getX(underline.getParent()) + heading["text_pos"][0]
            line_left = underline.getX(underline.getParent()) - underline.getScale().getX() \
                + image_width * (12 / 256)
            assert abs(line_left - heading_left) < .001
            assert underline.getTexture().getNumComponents() == 4
            assert underline.getState().getAttrib(
                TransparencyAttrib.getClassType()).getMode() == TransparencyAttrib.MAlpha
        initial_ability_lines = first.ability_label['text'].splitlines()
        assert all(line.startswith("    ") for line in initial_ability_lines[1:])
        assert first.ability_label['text_pos'][-1] - first.race_list_frame.getZ() >= .5
        assert min(button.getZ(first.screen_frame) for button in first.race_buttons) >= -.7
        assert min(button.getZ(first.screen_frame) for button in first.class_buttons) >= -.7
        picker_groups = (first.race_buttons, first.alignment_buttons,
                         first.gender_buttons, first.class_buttons)
        picker_buttons = tuple(button for group in picker_groups for button in group)
        for button in picker_buttons:
            assert button['text']
            assert button.component('text0').fg[3] > 0
            assert button.component('text3').fg[3] > 0
            assert button['state'] == gui.DGG.DISABLED
            assert abs(button.getScale().getX() - ui.BODY) < .001
            assert abs(button.getX() - .05) < .001
            assert button['text_pos'] == (1.25, -.32)
            assert abs((button['text_pos'][0] - .85) * button['scale'] - .02) < .001
            assert abs((button['text_pos'][1] + .52) * button['scale'] - .01) < .001
        for group in picker_groups:
            row_positions = [button.getZ() for button in group]
            assert all(abs((first_z - second_z) - .075) < .001
                       for first_z, second_z in zip(row_positions, row_positions[1:]))
        disabled_gray = (.6, .6, .6, 1)
        assert all(button.component('text3').fg == disabled_gray
                   for button in (*first.race_buttons, *first.class_buttons))
        assert radio1.indicator.getState().getAttrib(
            TransparencyAttrib.getClassType()).getMode() == TransparencyAttrib.MAlpha
        monkeypatch.setattr(chargen_page.character_creation, "roll_base_stats",
                            lambda: dict.fromkeys(chargen_page.character_creation.ABILITY_NAMES, 10))
        first.handle_roll_button()
        assert all(line.startswith("    ") for line in first.ability_label['text'].splitlines()[1:])
        assert all(not underline.isEmpty() for underline in first.heading_underlines.values())
        first.new_char.char_race = chargen_page.race.Race.Human
        first.new_char.char_alignment = chargen_page.alignment.Alignment.Lawful
        first.update_class_buttons()
        disabled_classes = [button for button in first.class_buttons
                            if button['state'] == gui.DGG.DISABLED]
        enabled_classes = [button for button in first.class_buttons
                           if button['state'] == gui.DGG.NORMAL]
        assert disabled_classes
        assert all(button.component('text3').fg == disabled_gray for button in disabled_classes)
        assert any(button.component('text0').fg != disabled_gray for button in enabled_classes)
        selected_at_limit = enabled_classes[:3]
        assert len(selected_at_limit) == 3
        first.selected_classes = [button['extraArgs'][0] for button in selected_at_limit]
        first.update_class_buttons()
        limited_classes = [button for button in first.class_buttons
                           if button['state'] == gui.DGG.DISABLED]
        assert limited_classes
        assert all(button.component('text3').fg == disabled_gray for button in limited_classes)
        assert all(button['state'] == gui.DGG.NORMAL
                   and button.component('text0').fg != disabled_gray
                   for button in selected_at_limit)
        radio1.check()
        assert radio1.indicator.guiItem.getState() == 1
        radio2.check()
        assert radio1.indicator.guiItem.getState() == 0
        assert radio2.indicator.guiItem.getState() == 1
        checkbox = first.class_buttons[0]
        checkbox.commandFunc(None)
        assert checkbox.indicator.guiItem.getState() == 1
        checkbox.commandFunc(None)
        assert checkbox.indicator.guiItem.getState() == 0
        assert "chargen_1" in first.screen_frame['frameTexture']
        ui.clear_gui()
        character = Character()
        for stat in ("strength", "intelligence", "wisdom", "dexterity", "constitution", "charisma"):
            setattr(character, stat, 10)
        second = Chargen(base, ui, character)
        second.display_second_page()
        assert character.model == "fighter"
        assert [button['text'] for button in second.model_buttons] == [
            "Fighter", "Thief", "Wizard", "Cleric"]
        for choice, button in zip(second.MODEL_CHOICES, second.model_buttons):
            button.commandFunc(None)
            assert character.model == choice
            assert second.selected_model == [choice]
        second.handle_reset_button()
        assert character.model == "cleric"
        completed = []
        monkeypatch.setattr(chargen_page.messenger, "send",
                            lambda event, args: completed.append((event, args)))
        second.handle_name_submit("  Hero  ")
        assert completed == [("chargen_done", [character])]
        assert character.name == "Hero" and character.model == "cleric"
        assert all(button.getScale().getX() >= .07
                   for button in (*second.stat_dec_buttons.values(),
                                  *second.stat_inc_buttons.values()))
        second.calculate_modifiers()
        second.display_attack_values()
        assert second.modifiers_label.getZ() - second.attacks_label.getZ() >= .5
        assert second.attacks_label.getZ() - second.hp_label.getZ() >= .3
        second.reveal_name_entry()
        assert second.name_entry.getParent().getZ(second.screen_frame) >= -.70
        assert "chargen_2" in second.screen_frame['frameTexture']
        assert second.name_entry['relief'] is None
        assert second.name_entry.getState().getAttrib(
            TransparencyAttrib.getClassType()).getMode() == TransparencyAttrib.MAlpha
        ui.clear_gui()
        reopened = Chargen(base, ui, character)
        reopened.display_second_page()
        assert reopened.selected_model == ["cleric"]
        assert reopened.model_buttons[-1].indicator.guiItem.getState() == 1
    finally:
        base.destroy()