"""Write synth MIDI cues and render them through AMY.

Run with `python src/tools/sounds/generate_synth.py` from the project root.
"""

from pathlib import Path
from typing import Any

from tools.sounds.amy_engine import (
    MUSIC_DIR,
    PRESET_DIR,
    load_cues,
    load_presets,
    render_midi,
    stop,
    write_wav,
)
from tools.sounds.midi_io import DEFAULT_PPQ, write_midi


PPQ = DEFAULT_PPQ


def generate_synth(
    assets_dir=None,
    missing_only=False,
    write_midi_files=True,
    render_audio=True,
):
    assets_dir = Path(assets_dir) if assets_dir is not None else MUSIC_DIR.parent
    music_dir = assets_dir / "music"
    preset_dir = assets_dir / "synpresets"
    sfx_dir = assets_dir / "sfx"
    music_dir.mkdir(parents=True, exist_ok=True)
    sfx_dir.mkdir(parents=True, exist_ok=True)

    paths = []
    if write_midi_files and (preset_dir.is_dir() or PRESET_DIR.is_dir()):
        for name, score in SCORES.items():
            midi_path = music_dir / f"{name}.mid"
            paths.append(midi_path)
            if missing_only and midi_path.exists():
                continue
            bpm = int(score["bpm"])
            write_midi(
                midi_path,
                score["tracks"],
                ppq=PPQ,
                tempo=int(60_000_000 / bpm),
            )

    cues = load_cues(music_dir)
    presets = load_presets(preset_dir if preset_dir.is_dir() else PRESET_DIR)
    if not cues["cues"] or not presets:
        return paths

    if render_audio:
        try:
            for name, cue in cues["cues"].items():
                midi_path = music_dir / cue["midi"]
                if not midi_path.exists():
                    continue
                wav_path = _wav_path(cue, name, music_dir, sfx_dir)
                paths.append(wav_path)
                if missing_only and wav_path.exists():
                    continue
                samples = render_midi(midi_path, cue, presets)
                write_wav(wav_path, samples)
        finally:
            stop()
    return paths


def _wav_path(cue, name, music_dir, sfx_dir):
    if cue.get("kind") == "sfx":
        return sfx_dir / f"synth_{name}.wav"
    return music_dir / f"{name}.wav"


def _n(channel, beat, note, duration, velocity=96):
    return (
        int(round(beat * PPQ)),
        channel - 1,
        int(note),
        int(velocity),
        max(1, int(round(duration * PPQ))),
    )


def _line(channel, events, velocity=96):
    return [_n(channel, beat, note, duration, vel) for beat, note, duration, vel in events]


# Short dungeon-synth cues. Dungeon and combat sit in A aeolian / E phrygian;
# camp and shop use D dorian, after the minor and modal language of the
# feedback samples. Notes are beat-timed: (beat, midi, duration, velocity).
SCORES: dict[str, Any] = {
    "combat_start": {
        "bpm": 84,
        "tracks": [
            _line(
                1,
                [
                    (0.0, 69, 0.7, 96),
                    (0.75, 72, 0.45, 92),
                    (1.25, 76, 0.9, 100),
                    (2.25, 74, 0.45, 90),
                    (2.75, 72, 0.45, 88),
                    (3.25, 71, 0.45, 94),
                    (3.75, 69, 1.4, 98),
                ],
            ),
            _line(
                2,
                [
                    (0.0, 57, 2.2, 72),
                    (0.0, 64, 2.2, 66),
                    (2.25, 55, 1.4, 70),
                    (2.25, 62, 1.4, 64),
                    (3.75, 57, 1.5, 74),
                    (3.75, 64, 1.5, 68),
                ],
            ),
            _line(
                3,
                [
                    (0.0, 45, 5.2, 78),
                    (0.0, 52, 5.2, 64),
                ],
            ),
            _line(
                4,
                [
                    (0.0, 52, 2.2, 70),
                    (0.0, 57, 2.2, 64),
                    (2.25, 50, 1.4, 68),
                    (2.25, 57, 1.4, 62),
                    (3.75, 52, 1.5, 72),
                    (3.75, 59, 1.5, 64),
                ],
            ),
            _line(
                10,
                [
                    (0.0, 36, 0.25, 112),
                    (2.25, 36, 0.25, 108),
                    (3.75, 36, 0.3, 116),
                    (4.5, 38, 0.2, 96),
                ],
            ),
        ],
    },
    "treasure": {
        "bpm": 92,
        "tracks": [
            _line(
                1,
                [
                    (0.0, 62, 0.4, 88),
                    (0.35, 65, 0.4, 90),
                    (0.7, 69, 0.4, 94),
                    (1.05, 74, 0.55, 98),
                    (1.7, 72, 0.4, 90),
                    (2.05, 74, 0.4, 94),
                    (2.4, 77, 0.7, 100),
                    (3.2, 81, 1.2, 104),
                ],
            ),
            _line(
                2,
                [
                    (0.7, 74, 0.7, 78),
                    (1.5, 77, 0.55, 82),
                    (2.15, 81, 0.8, 86),
                    (3.1, 77, 0.5, 80),
                    (3.6, 74, 1.1, 84),
                ],
            ),
            _line(
                3,
                [
                    (0.0, 50, 2.3, 64),
                    (0.0, 57, 2.3, 58),
                    (2.4, 53, 2.3, 66),
                    (2.4, 57, 2.3, 60),
                ],
            ),
            _line(
                4,
                [
                    (1.05, 86, 0.7, 84),
                    (2.4, 89, 0.8, 88),
                    (3.4, 93, 1.2, 92),
                ],
            ),
        ],
    },
    "danger": {
        "bpm": 66,
        "tracks": [
            _line(
                1,
                [
                    (0.0, 64, 0.7, 90),
                    (0.8, 65, 0.45, 96),
                    (1.4, 64, 0.9, 92),
                    (2.5, 62, 0.7, 88),
                    (3.3, 59, 1.5, 94),
                ],
            ),
            _line(
                2,
                [
                    (0.0, 40, 4.8, 80),
                    (0.0, 47, 4.8, 66),
                ],
            ),
            _line(
                3,
                [
                    (0.0, 52, 2.4, 68),
                    (0.0, 59, 2.4, 60),
                    (2.5, 50, 2.3, 70),
                    (2.5, 53, 2.3, 62),
                ],
            ),
            _line(
                4,
                [
                    (0.0, 36, 0.45, 114),
                    (2.5, 36, 0.5, 118),
                    (3.6, 33, 0.55, 120),
                ],
            ),
            _line(
                10,
                [
                    (0.0, 36, 0.2, 108),
                    (1.4, 36, 0.2, 96),
                    (2.5, 36, 0.22, 114),
                    (3.6, 38, 0.2, 100),
                ],
            ),
        ],
    },
    "encounter": {
        "bpm": 78,
        "tracks": [
            _line(
                1,
                [
                    (0.0, 69, 0.55, 88),
                    (0.6, 72, 0.45, 86),
                    (1.1, 76, 1.1, 92),
                    (2.3, 74, 0.5, 84),
                    (2.85, 72, 0.5, 82),
                    (3.4, 69, 1.3, 88),
                ],
            ),
            _line(
                2,
                [
                    (0.0, 57, 0.35, 80),
                    (0.5, 60, 0.35, 76),
                    (1.0, 64, 0.35, 82),
                    (1.5, 69, 0.55, 84),
                    (2.3, 64, 0.35, 76),
                    (2.8, 60, 0.35, 74),
                    (3.3, 57, 1.2, 80),
                ],
            ),
            _line(
                3,
                [
                    (0.0, 52, 2.2, 66),
                    (0.0, 57, 2.2, 60),
                    (2.3, 50, 2.4, 64),
                    (2.3, 57, 2.4, 58),
                ],
            ),
            _line(
                4,
                [
                    (0.0, 45, 4.7, 70),
                ],
            ),
        ],
    },
    "camp": {
        "bpm": 68,
        "tracks": [
            _line(
                1,
                [
                    (0.0, 62, 0.9, 78),
                    (1.0, 65, 0.6, 74),
                    (1.7, 69, 1.1, 80),
                    (2.9, 67, 0.6, 72),
                    (3.6, 65, 0.7, 74),
                    (4.4, 62, 1.6, 78),
                ],
            ),
            _line(
                2,
                [
                    (0.0, 50, 0.7, 70),
                    (0.8, 57, 0.7, 68),
                    (1.6, 62, 0.8, 72),
                    (2.6, 65, 0.8, 70),
                    (3.6, 62, 0.8, 68),
                    (4.5, 57, 1.4, 72),
                ],
            ),
            _line(
                3,
                [
                    (0.0, 53, 2.8, 60),
                    (0.0, 57, 2.8, 54),
                    (2.9, 50, 3.0, 62),
                    (2.9, 57, 3.0, 56),
                ],
            ),
            _line(
                4,
                [
                    (0.0, 38, 5.9, 66),
                    (0.0, 45, 5.9, 52),
                ],
            ),
        ],
    },
    "shop": {
        "bpm": 96,
        "tracks": [
            _line(
                1,
                [
                    (0.0, 62, 0.35, 90),
                    (0.4, 65, 0.35, 84),
                    (0.8, 69, 0.35, 88),
                    (1.2, 65, 0.35, 82),
                    (1.6, 62, 0.35, 90),
                    (2.0, 69, 0.35, 86),
                    (2.4, 72, 0.35, 90),
                    (2.8, 69, 0.35, 84),
                    (3.2, 67, 0.35, 86),
                    (3.6, 65, 0.7, 88),
                ],
            ),
            _line(
                2,
                [
                    (0.0, 74, 0.8, 76),
                    (1.0, 77, 0.5, 78),
                    (1.6, 74, 0.7, 76),
                    (2.4, 81, 0.8, 82),
                    (3.3, 77, 1.0, 78),
                ],
            ),
            _line(
                3,
                [
                    (0.0, 50, 1.9, 68),
                    (0.0, 57, 1.9, 58),
                    (2.0, 48, 2.3, 66),
                    (2.0, 55, 2.3, 56),
                ],
            ),
            _line(
                4,
                [
                    (0.2, 69, 0.5, 64),
                    (1.2, 72, 0.5, 62),
                    (2.2, 74, 0.6, 66),
                    (3.2, 69, 0.9, 64),
                ],
            ),
        ],
    },
    "hit": {
        "bpm": 120,
        "tracks": [
            _line(11, [(0.0, 64, 0.16, 108), (0.07, 71, 0.18, 96)]),
            _line(12, [(0.0, 38, 0.22, 124)]),
        ],
    },
    "chest": {
        "bpm": 120,
        "tracks": [
            _line(11, [(0.0, 57, 0.18, 100), (0.1, 62, 0.22, 94), (0.22, 65, 0.28, 90)]),
            _line(12, [(0.16, 81, 0.4, 88), (0.3, 86, 0.45, 84)]),
        ],
    },
}


if __name__ == "__main__":
    generate_synth()
