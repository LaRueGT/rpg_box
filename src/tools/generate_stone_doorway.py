"""Compatibility imports for the relocated encounter drawing generator."""

from pathlib import Path

if __package__:
    from tools.drawings.generate_stone_doorway import *  # noqa: F403
    from tools.drawings.generate_stone_doorway import ensure_stone_doorway as _ensure_stone_doorway
else:
    from drawings.generate_stone_doorway import *  # noqa: F403
    from drawings.generate_stone_doorway import ensure_stone_doorway as _ensure_stone_doorway


def ensure_stone_doorway(assets_dir=None):
    if assets_dir is None:
        assets_dir = Path(__file__).resolve().parents[2] / "assets" / "scenes"
    return _ensure_stone_doorway(assets_dir)


if __name__ == "__main__":
    ensure_stone_doorway()