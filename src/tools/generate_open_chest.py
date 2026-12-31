"""Compatibility imports for the item-management chest drawing generator."""

from pathlib import Path

if __package__:
    from tools.drawings.generate_open_chest import *  # noqa: F403
    from tools.drawings.generate_open_chest import ensure_open_chest as _ensure_open_chest
else:
    from drawings.generate_open_chest import *  # noqa: F403
    from drawings.generate_open_chest import ensure_open_chest as _ensure_open_chest


def ensure_open_chest(assets_dir=None):
    if assets_dir is None:
        assets_dir = Path(__file__).resolve().parents[2] / "assets" / "ui"
    return _ensure_open_chest(assets_dir)


if __name__ == "__main__":
    ensure_open_chest()
