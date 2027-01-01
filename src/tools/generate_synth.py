"""Compatibility imports for the relocated synth generator."""

from pathlib import Path

if __package__:
    from tools.sounds.generate_synth import *  # noqa: F403
    from tools.sounds.generate_synth import generate_synth as _generate_synth
else:
    from sounds.generate_synth import *  # noqa: F403
    from sounds.generate_synth import generate_synth as _generate_synth


def generate_synth(assets_dir=None, missing_only=False):
    if assets_dir is None:
        assets_dir = Path(__file__).resolve().parents[2] / "assets"
    return _generate_synth(assets_dir, missing_only=missing_only)


if __name__ == "__main__":
    generate_synth()
