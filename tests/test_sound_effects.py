from types import SimpleNamespace
from unittest.mock import Mock
import wave

import pytest
from direct.gui import DirectGuiGlobals as DGG
from direct.gui.DirectGui import DirectButton
from direct.showbase.ShowBase import ShowBase
from panda3d.core import loadPrcFileData

from rules.adventure import MovementResult
from tools.sounds.generate_sounds import generate_sounds
from ui.gui import GuiRoot
from ui.pages.exploration_page import ExplorationPage


def test_generated_sounds_are_distinct_single_events(tmp_path):
    paths = generate_sounds(tmp_path)
    assert len(paths) == 16
    for prefix in ("footstep", "button_click", "dice_roll", "coin_ting"):
        variants = [path for path in paths if path.name.startswith(prefix)]
        assert len({path.read_bytes() for path in variants}) == 4
        for path in variants:
            with wave.open(str(path), "rb") as sound:
                assert (
                    sound.getnchannels(),
                    sound.getsampwidth(),
                    sound.getframerate(),
                ) == (1, 2, 44100)
                duration = sound.getnframes() / sound.getframerate()
                assert (
                    0
                    < duration
                    < (0.7 if prefix in {"dice_roll", "coin_ting"} else 0.3)
                )
    original = [path.read_bytes() for path in paths]
    assert [path.read_bytes() for path in generate_sounds(tmp_path)] == original


def test_generate_missing_sounds_preserves_existing_files(tmp_path):
    existing = tmp_path / "footstep_1.wav"
    existing.write_bytes(b"existing sound")
    paths = generate_sounds(tmp_path, missing_only=True)
    assert len(paths) == 16
    assert existing.read_bytes() == b"existing sound"
    assert all(path.exists() for path in paths)


def test_gui_generates_missing_sounds_at_startup(tmp_path, monkeypatch):
    monkeypatch.setattr("ui.gui.__file__", str(tmp_path / "src" / "ui" / "gui.py"))
    sound_dir = tmp_path / "assets" / "sfx"
    sound_dir.mkdir(parents=True)
    existing = sound_dir / "footstep_1.wav"
    generate_sounds(sound_dir)
    original = existing.read_bytes()
    (sound_dir / "button_click_4.wav").unlink()
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    try:
        # Font paths also follow the temporary project root.
        monkeypatch.setattr(base.loader, "loadFont", lambda path: Mock())
        monkeypatch.setattr("ui.gui.DirectFrame", Mock())
        ui = GuiRoot(base)
        assert len(ui.footstep_sounds) == 4
        assert len(ui.dice_roll_sounds) == 4
        assert len(ui.coin_ting_sounds) == 4
        assert DGG.getDefaultClickSound() is not None
        assert (sound_dir / "button_click_4.wav").exists()
        assert existing.read_bytes() == original
    finally:
        DGG.setDefaultClickSound(None)
        base.destroy()


def test_reload_sounds_replaces_loaded_sounds_and_default_click(tmp_path, monkeypatch):
    monkeypatch.setattr("ui.gui.__file__", str(tmp_path / "src" / "ui" / "gui.py"))
    sound_dir = tmp_path / "assets" / "sfx"
    generate_sounds(sound_dir)
    loader = SimpleNamespace(loadSfx=Mock(side_effect=lambda path: Mock(name=path)))
    manager = Mock()
    ui = GuiRoot.__new__(GuiRoot)
    ui.base_window = SimpleNamespace(loader=loader, sfxManagerList=[manager])
    try:
        ui.reload_sounds()
        first_footsteps = ui.footstep_sounds
        first_dice_rolls = ui.dice_roll_sounds
        first_coin_tings = ui.coin_ting_sounds
        first_click = DGG.getDefaultClickSound()
        generate_sounds(sound_dir)
        ui.reload_sounds()
        assert len(ui.footstep_sounds) == 4
        assert len(ui.dice_roll_sounds) == 4
        assert len(ui.coin_ting_sounds) == 4
        assert ui.footstep_sounds[0] is not first_footsteps[0]
        assert ui.dice_roll_sounds[0] is not first_dice_rolls[0]
        assert ui.coin_ting_sounds[0] is not first_coin_tings[0]
        assert DGG.getDefaultClickSound() is not first_click
        assert loader.loadSfx.call_count == 26
        assert manager.uncacheSound.call_count == 26
        for path in sound_dir.glob("button_click_*.wav"):
            path.unlink()
        ui.reload_sounds()
        assert DGG.getDefaultClickSound() is None
    finally:
        DGG.setDefaultClickSound(None)


def test_default_click_sound_is_used_by_direct_buttons():
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    try:
        ui = GuiRoot(base)
        button = DirectButton(parent=ui.base_frame)
        assert DGG.getDefaultClickSound() is not None
        assert button["clickSound"] == DGG.getDefaultClickSound()
        button.destroy()
    finally:
        DGG.setDefaultClickSound(None)
        base.destroy()


def test_footstep_selects_a_variation(monkeypatch):
    sounds = [Mock(), Mock()]
    ui = SimpleNamespace(footstep_sounds=sounds)
    monkeypatch.setattr("ui.gui.random.choice", lambda choices: choices[1])
    GuiRoot.play_footstep(ui)
    sounds[0].play.assert_not_called()
    sounds[1].play.assert_called_once()
    GuiRoot.play_footstep(SimpleNamespace(footstep_sounds=[]))


def test_dice_roll_selects_a_variation(monkeypatch):
    sounds = [Mock(), Mock()]
    ui = SimpleNamespace(dice_roll_sounds=sounds)
    monkeypatch.setattr("ui.gui.random.choice", lambda choices: choices[1])
    GuiRoot.play_dice_roll(ui)
    sounds[0].play.assert_not_called()
    sounds[1].play.assert_called_once()
    GuiRoot.play_dice_roll(SimpleNamespace(dice_roll_sounds=[]))


def test_coin_ting_selects_a_variation(monkeypatch):
    sounds = [Mock(), Mock()]
    ui = SimpleNamespace(coin_ting_sounds=sounds)
    monkeypatch.setattr("ui.gui.random.choice", lambda choices: choices[1])
    GuiRoot.play_coin_ting(ui)
    sounds[0].play.assert_not_called()
    sounds[1].play.assert_called_once()
    GuiRoot.play_coin_ting(SimpleNamespace(coin_ting_sounds=[]))


@pytest.mark.parametrize(
    "movement",
    [
        MovementResult(),
        MovementResult(exit_area_id="outside"),
        MovementResult(encounter_id="door"),
    ],
)
def test_no_footstep_without_cell_change(monkeypatch, movement):
    ui = SimpleNamespace(play_footstep=Mock())
    page = SimpleNamespace(
        session=object(),
        ui=ui,
        _set_story=Mock(),
        prompt={},
        buttons=SimpleNamespace(clear_items=Mock()),
        _add_button=Mock(),
        handle_choice=Mock(),
        _view_member=Mock(),
    )
    monkeypatch.setattr(
        "ui.pages.exploration_page.adventure.move_forward", lambda session: movement
    )
    ExplorationPage._move_forward(page)
    ui.play_footstep.assert_not_called()


@pytest.mark.parametrize("encounter", [None, "guard"])
def test_footstep_on_cell_change_even_when_encounter_starts(monkeypatch, encounter):
    ui = SimpleNamespace(play_footstep=Mock())
    page = SimpleNamespace(
        session=object(),
        ui=ui,
        _dismiss_exit_prompt=Mock(),
        _sync_view=Mock(),
        show_scene=Mock(),
    )
    monkeypatch.setattr(
        "ui.pages.exploration_page.adventure.move_forward",
        lambda session: MovementResult(moved=True, encounter_id=encounter),
    )
    monkeypatch.setattr(
        "ui.pages.exploration_page.adventure.scene_for_session", lambda session: {}
    )
    ExplorationPage._move_forward(page)
    ui.play_footstep.assert_called_once()
