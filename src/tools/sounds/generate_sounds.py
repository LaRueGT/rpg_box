"""Generate deterministic, single-event sound effects as 16-bit mono WAVs.

Run with `python src/tools/sounds/generate_sounds.py` from the project root.
"""

from pathlib import Path
import wave

import numpy as np


SAMPLE_RATE = 44100
VARIANTS = 4


def footstep(rng, index):
    duration = 0.22 + index * 0.008
    t = np.arange(int(SAMPLE_RATE * duration)) / SAMPLE_RATE
    noise = rng.normal(0, 1, len(t))
    # A low thud followed by a short textured scrape.
    thud = np.sin(2 * np.pi * (95 - index * 5) * t) * np.exp(-t * 28)
    scrape = np.convolve(noise, np.ones(12) / 12, mode="same") * np.exp(-t * 23)
    envelope = np.minimum(t / 0.003, 1) * np.minimum((duration - t) / 0.015, 1)
    return (0.52 * thud + 0.7 * scrape) * envelope


def button_click(rng, index):
    duration = 0.075 + index * 0.003
    t = np.arange(int(SAMPLE_RATE * duration)) / SAMPLE_RATE
    noise = rng.normal(0, 1, len(t))
    tone = np.sin(2 * np.pi * (1250 + index * 90) * t) * np.exp(-t * 110)
    envelope = np.minimum(t / 0.001, 1) * np.minimum((duration - t) / 0.008, 1)
    return (0.30 * tone + 0.20 * noise * np.exp(-t * 160)) * envelope


def generate_sounds(output_dir=None, missing_only=False):
    directory = (Path(output_dir) if output_dir is not None
                 else Path(__file__).resolve().parents[3] / "assets" / "sfx")
    directory.mkdir(parents=True, exist_ok=True)
    paths = []
    for kind, synthesize, seed in (("footstep", footstep, 100),
                                    ("button_click", button_click, 200)):
        for index in range(VARIANTS):
            path = directory / f"{kind}_{index + 1}.wav"
            paths.append(path)
            if missing_only and path.exists():
                continue
            samples = synthesize(np.random.default_rng(seed + index), index)
            pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2")
            with wave.open(str(path), "wb") as sound:
                sound.setnchannels(1)
                sound.setsampwidth(2)
                sound.setframerate(SAMPLE_RATE)
                sound.writeframes(pcm.tobytes())
    return paths


if __name__ == "__main__":
    generate_sounds()