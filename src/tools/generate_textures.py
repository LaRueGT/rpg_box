"""Compatibility imports for the relocated world texture generator."""

from pathlib import Path

if __package__:
    from tools.tex.generate_textures import *  # noqa: F403
    from tools.tex.generate_textures import ensure_textures as _ensure_textures
else:
    from tex.generate_textures import *  # noqa: F403
    from tex.generate_textures import ensure_textures as _ensure_textures


def ensure_textures(assets_dir=None, variants=2):
    if assets_dir is None:
        assets_dir = Path(__file__).resolve().parents[2] / "assets" / "textures"
    return _ensure_textures(assets_dir, variants)


if __name__ == "__main__":
    ensure_textures()