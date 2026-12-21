"""Compatibility imports for the relocated encounter character generator."""

from pathlib import Path

if __package__:
    from tools.drawings.generate_chainmail_guard import *  # noqa: F403
    from tools.drawings.generate_chainmail_guard import ensure_chainmail_guard as _ensure_chainmail_guard
else:
    from drawings.generate_chainmail_guard import *  # noqa: F403
    from drawings.generate_chainmail_guard import ensure_chainmail_guard as _ensure_chainmail_guard


def ensure_chainmail_guard(assets_dir=None):
    if assets_dir is None:
        assets_dir = Path(__file__).resolve().parents[2] / "assets" / "characters"
    return _ensure_chainmail_guard(assets_dir)


if __name__ == "__main__":
    ensure_chainmail_guard()