"""Synth presets, MIDI cues, AMY rendering, and encounter music hooks."""

from pathlib import Path
from unittest.mock import Mock
import json
import wave

from protocol.views import EncounterView
from tools.sounds.amy_engine import (
    all_notes_off,
    load_cues,
    load_presets,
    render_midi,
    setup_cue_synths,
    start_offline,
    stop,
)
from tools.sounds.generate_synth import generate_synth
from tools.sounds.midi_io import read_midi, write_midi
from ui.audio import GameAudio


ASSETS = Path(__file__).resolve().parents[1] / "assets"


def test_synpresets_cover_the_dungeon_synth_ensemble():
    presets = load_presets(ASSETS / "synpresets")
    assert {
        "flute",
        "recorder",
        "pipes",
        "organ",
        "harpsichord",
        "harp",
        "strings",
        "choir",
        "drone",
        "bells",
        "chimes",
        "timpani",
        "skin_drum",
    } <= set(presets)
    assert presets["flute"]["patch"] == 151
    assert presets["pipes"]["patch"] == 145
    assert presets["harpsichord"]["patch"] == 146
    assert presets["choir"]["user_patch"] == 1026
    assert presets["drone"]["user_patch"] == 1025
    assert presets["skin_drum"]["user_patch"] == 1024


def test_music_cues_point_at_midi_and_known_presets():
    presets = load_presets(ASSETS / "synpresets")
    catalog = load_cues(ASSETS / "music")
    assert catalog["encounter_cues"]["treasure"] == "treasure"
    assert catalog["encounter_cues"]["trap"] == "danger"
    assert catalog["cues"]["combat_start"].get("then") is None
    assert catalog["cues"]["combat_start"].get("loop") is False
    assert "combat_loop" not in catalog["cues"]
    for name, cue in catalog["cues"].items():
        midi_path = ASSETS / "music" / cue["midi"]
        assert midi_path.exists(), name
        midi = read_midi(midi_path)
        assert any(event.kind == "note_on" for event in midi.events)
        for preset_id in cue["parts"].values():
            assert preset_id in presets


def test_midi_round_trip_preserves_notes(tmp_path):
    path = tmp_path / "scale.mid"
    write_midi(
        path,
        [[(0, 0, 60, 100, 240), (240, 0, 64, 90, 240)]],
        ppq=480,
        tempo=500_000,
    )
    midi = read_midi(path)
    notes = [event.note for event in midi.events if event.kind == "note_on"]
    assert notes == [60, 64]
    assert midi.events[0].kind == "tempo"


def test_generate_synth_renders_audible_stereo_wavs(tmp_path):
    (tmp_path / "synpresets").mkdir()
    (tmp_path / "music").mkdir()
    for path in (ASSETS / "synpresets").glob("*.json"):
        (tmp_path / "synpresets" / path.name).write_text(path.read_text())
    (tmp_path / "music" / "cues.json").write_text(
        (ASSETS / "music" / "cues.json").read_text()
    )
    paths = generate_synth(tmp_path)
    wavs = [path for path in paths if path.suffix == ".wav"]
    assert wavs
    try:
        for path in wavs:
            with wave.open(str(path), "rb") as sound:
                assert sound.getnchannels() == 2
                assert sound.getframerate() == 44100
                frames = sound.readframes(sound.getnframes())
                assert any(frames)
    finally:
        stop()


def test_render_midi_uses_fm_presets():
    presets = load_presets(ASSETS / "synpresets")
    cue = json.loads((ASSETS / "music" / "cues.json").read_text())["cues"]["treasure"]
    samples = render_midi(ASSETS / "music" / "treasure.mid", cue, presets)
    stop()
    assert samples.shape[1] == 2
    assert float(abs(samples).max()) > 0.05


def test_game_audio_selects_encounter_cues():
    audio = GameAudio.__new__(GameAudio)
    audio.cues = {"treasure": {"kind": "music"}, "danger": {"kind": "music"}}
    audio.encounter_cues = {"treasure": "treasure", "trap": "danger"}
    audio.play_cue = Mock()
    GameAudio.play_encounter(audio, "treasure")
    GameAudio.play_encounter(audio, "trap")
    GameAudio.play_encounter(audio, "drama_roll")
    assert [call.args[0] for call in audio.play_cue.call_args_list] == [
        "treasure",
        "danger",
    ]


def test_notes_off_skips_synths_that_were_never_created(capsys):
    presets = load_presets(ASSETS / "synpresets")
    cue = load_cues(ASSETS / "music")["cues"]["encounter"]
    start_offline()
    try:
        setup_cue_synths(cue, presets, reset=True)
        all_notes_off((11, 12, 13, 14))
        all_notes_off()
    finally:
        stop()
    captured = capsys.readouterr()
    assert "not defined" not in captured.out
    assert "not defined" not in captured.err


def test_encounter_view_includes_subtype():
    view = EncounterView("chest", "Wooden chest", "Open it?", subtype="treasure")
    assert view.subtype == "treasure"
