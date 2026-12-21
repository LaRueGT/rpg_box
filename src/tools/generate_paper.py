"""Compatibility imports for the relocated paper texture generator."""

from pathlib import Path

if __package__:
    from tools.tex.generate_paper import *  # noqa: F403
    from tools.tex.generate_paper import ensure_paper as _ensure_paper
else:
    from tex.generate_paper import *  # noqa: F403
    from tex.generate_paper import ensure_paper as _ensure_paper


def ensure_paper(assets_dir=None, pages=("chargen_1", "chargen_2", "character_sheet", "item_management")):
    if assets_dir is None:
        assets_dir = Path(__file__).resolve().parents[2] / "assets" / "ui"
    return _ensure_paper(assets_dir, pages)


if __name__ == "__main__":
    ensure_paper()