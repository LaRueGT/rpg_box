from PIL import Image

from tools.generate_open_chest import ensure_open_chest, make_open_chest
from tools import generate_open_chest


def test_default_open_chest_creates_ui_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(generate_open_chest, "__file__",
                        str(tmp_path / "src" / "tools" / "generator.py"))
    path = ensure_open_chest()
    assert path == tmp_path / "assets" / "ui" / "open_chest_item_management.png"
    assert path.is_file()


def test_open_chest_is_deterministic_and_has_a_light_lining(tmp_path):
    first = tmp_path / "first.png"
    second = tmp_path / "second.png"

    make_open_chest(first)
    make_open_chest(second)

    assert first.read_bytes() == second.read_bytes()
    with Image.open(first) as image:
        assert image.size == (1280, 908)
        lining = image.getpixel((image.size[0] // 2, image.size[1] // 2))
        assert min(lining) > 160
        assert lining[0] > lining[2]


def test_open_chest_asset_is_preserved_and_missing_asset_recreated(tmp_path):
    path = ensure_open_chest(tmp_path)
    assert path.is_file()

    path.write_bytes(b"keep existing asset")
    assert ensure_open_chest(tmp_path) == path
    assert path.read_bytes() == b"keep existing asset"

    path.unlink()
    assert ensure_open_chest(tmp_path) == path
    with Image.open(path) as image:
        assert image.size == (1280, 908)
