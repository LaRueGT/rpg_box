"""AMY lifecycle, patch loading, and MIDI rendering or live playback helpers."""

from __future__ import annotations

from pathlib import Path
import json
import threading
import wave

import numpy as np

from tools.sounds.midi_io import read_midi, ticks_to_seconds


ASSETS_DIR = Path(__file__).resolve().parents[3] / "assets"
PRESET_DIR = ASSETS_DIR / "synpresets"
MUSIC_DIR = ASSETS_DIR / "music"
SAMPLE_RATE = 44100
BLOCK_SIZE = 256

_WAVE_NAMES = (
    "SINE",
    "PULSE",
    "SAW_DOWN",
    "SAW_UP",
    "TRIANGLE",
    "NOISE",
    "KS",
    "PCM",
    "ALGO",
)
_FILTER_NAMES = ("FILTER_NONE", "FILTER_LPF", "FILTER_BPF", "FILTER_HPF")
_RESET_NAMES = ("RESET_PATCH", "RESET_ALL_OSCS", "RESET_TIMEBASE")

_lock = threading.RLock()
_mode = None  # None, "offline", or "live"
_active_synths = set()


def load_presets(directory=None):
    directory = Path(directory) if directory is not None else PRESET_DIR
    presets = {}
    if not directory.is_dir():
        return presets
    for path in sorted(directory.glob("*.json")):
        preset = json.loads(path.read_text(encoding="utf-8"))
        presets[preset["id"]] = preset
    return presets


def load_cues(directory=None):
    directory = Path(directory) if directory is not None else MUSIC_DIR
    path = directory / "cues.json"
    if not path.exists():
        return {"cues": {}, "encounter_cues": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def _backend():
    import amy

    backend = getattr(amy, "_amy", None)
    if backend is None:
        raise RuntimeError("AMY's native synthesizer module is not available")
    return backend


def start_offline():
    """Start AMY without opening an audio device."""
    global _mode
    backend = _backend()

    with _lock:
        if _mode == "offline":
            return
        if _mode == "live":
            backend.stop()
        backend.start(0)
        _prepare()
        _mode = "offline"


def start_live():
    """Start AMY and send audio to the default speakers."""
    global _mode
    backend = _backend()

    with _lock:
        if _mode == "live":
            return True
        if _mode == "offline":
            backend.stop()
        try:
            backend.start(0)
            backend.live()
        except Exception:
            _mode = None
            try:
                backend.stop()
            except Exception:
                pass
            return False
        _prepare()
        _mode = "live"
        return True


def stop():
    global _mode
    backend = _backend()

    with _lock:
        if _mode is None:
            return
        try:
            backend.stop()
        finally:
            _mode = None
            _active_synths.clear()


def mode():
    return _mode


def apply_preset(synth, preset):
    import amy

    synth = int(synth)
    voices = int(preset.get("num_voices", 4))
    level = float(preset.get("synth_level", 1.0))
    if "user_patch" in preset:
        patch = int(preset["user_patch"])
        for command in preset.get("commands", ()):
            amy.send(patch=patch, **_convert_command(command))
        amy.send(synth=synth, num_voices=voices, patch=patch, synth_level=level)
    else:
        amy.send(
            synth=synth,
            num_voices=voices,
            patch=int(preset["patch"]),
            synth_level=level,
        )
    _active_synths.add(synth)


def setup_cue_synths(cue, presets, reset=True):
    import amy

    if reset:
        amy.reset()
        _active_synths.clear()
        _prepare()
    for channel, preset_id in cue.get("parts", {}).items():
        preset = presets[preset_id]
        apply_preset(int(channel), preset)


def play_note(channel, note, velocity):
    import amy

    synth = int(channel)
    if synth not in _active_synths:
        return
    amy.send(synth=synth, note=int(note), vel=float(velocity))


def all_notes_off(channels=None):
    import amy

    targets = _active_synths if channels is None else (
        int(synth) for synth in channels
    )
    for synth in targets:
        if synth not in _active_synths:
            continue
        amy.send(synth=synth, vel=0)


def render_midi(midi_path, cue, presets, tail_seconds=0.45):
    """Render a MIDI cue to stereo float samples in offline mode."""
    backend = _backend()

    start_offline()
    midi = read_midi(midi_path)
    setup_cue_synths(cue, presets)
    events = [
        event
        for event in midi.events
        if event.kind in {"note_on", "note_off"}
    ]
    duration = 0.0
    if events:
        duration = ticks_to_seconds(events[-1].tick, midi.ppq, midi.tempo)
    duration += tail_seconds
    frames_needed = int(duration * SAMPLE_RATE)
    blocks = max(1, (frames_needed + BLOCK_SIZE - 1) // BLOCK_SIZE)
    chunks = []
    event_index = 0
    sample_cursor = 0
    with _lock:
        for _ in range(blocks):
            block_end = sample_cursor + BLOCK_SIZE
            while event_index < len(events):
                event = events[event_index]
                event_sample = int(
                    ticks_to_seconds(event.tick, midi.ppq, midi.tempo) * SAMPLE_RATE
                )
                if event_sample > sample_cursor:
                    break
                velocity = event.velocity / 127 if event.kind == "note_on" else 0
                play_note(event.channel, event.note, velocity)
                event_index += 1
            rendered = np.array(backend.render_to_list(), dtype=np.int16)
            chunks.append(rendered)
            sample_cursor = block_end
        all_notes_off()
    audio = np.hstack(chunks).astype(np.float32) / 32768.0
    return audio.reshape(-1, 2)


def write_wav(path, samples):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as sound:
        sound.setnchannels(2)
        sound.setsampwidth(2)
        sound.setframerate(SAMPLE_RATE)
        sound.writeframes(pcm.tobytes())
    return path


def _prepare():
    import amy

    amy.send(volume=1.7)
    amy.reverb(level=0.34, liveness=0.86, damping=0.52, xover_hz=2400)


def _convert_command(command):
    import amy

    converted = {}
    for key, value in command.items():
        if key == "wave" and isinstance(value, str):
            converted[key] = getattr(amy, value)
        elif key == "filter_type" and isinstance(value, str):
            converted[key] = getattr(amy, value)
        elif key == "reset" and isinstance(value, str):
            converted[key] = getattr(amy, value)
        else:
            converted[key] = value
    return converted
