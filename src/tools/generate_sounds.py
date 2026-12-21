"""Compatibility imports for the relocated sound generator."""

from pathlib import Path

if __package__:
    from tools.sounds.generate_sounds import *  # noqa: F403
    from tools.sounds.generate_sounds import generate_sounds as _generate_sounds
else:
    from sounds.generate_sounds import *  # noqa: F403
    from sounds.generate_sounds import generate_sounds as _generate_sounds


def generate_sounds(output_dir=None):
    if output_dir is None:
        output_dir = Path(__file__).resolve().parents[2] / "assets" / "sfx"
    return _generate_sounds(output_dir)


if __name__ == "__main__":
    generate_sounds()