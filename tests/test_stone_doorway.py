from PIL import Image
import pytest

from direct.showbase.ShowBase import ShowBase
from panda3d.core import loadPrcFileData

from client_support import connect
from model.game_session import GameSession
from model.party import Party
from rules import adventure
from tools.generate_stone_doorway import ensure_stone_doorway, make_stone_doorway
from tools import generate_stone_doorway
from ui import gui
from ui.pages.matte_menu_page import MatteMenu


def test_default_stone_doorway_creates_scenes_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(generate_stone_doorway, "__file__",
                        str(tmp_path / "src" / "tools" / "generator.py"))
    path = ensure_stone_doorway()
    assert path == tmp_path / "assets" / "scenes" / "stone_doorway.png"
    assert path.is_file()


def test_stone_doorway_is_deterministic_pixel_art(tmp_path):
    first = tmp_path / "first.png"
    second = tmp_path / "second.png"

    make_stone_doorway(first)
    make_stone_doorway(second)

    assert first.read_bytes() == second.read_bytes()
    with Image.open(first) as image:
        assert image.size == (512, 384)
        assert len(image.getcolors(maxcolors=512 * 384)) > 10
        for y in range(0, image.height, 4):
            for x in range(0, image.width, 4):
                color = image.getpixel((x, y))
                assert all(image.getpixel((x + dx, y + dy)) == color
                           for dx in range(4) for dy in range(4))


def test_stone_doorway_asset_is_preserved_and_missing_asset_recreated(tmp_path):
    path = ensure_stone_doorway(tmp_path)
    assert path.is_file()

    path.write_bytes(b"keep existing asset")
    assert ensure_stone_doorway(tmp_path) == path
    assert path.read_bytes() == b"keep existing asset"

    path.unlink()
    assert ensure_stone_doorway(tmp_path) == path
    with Image.open(path) as image:
        assert image.size == (512, 384)


def test_matte_menu_renders_entrance_art_in_standard_left_layout(tmp_path):
    doorway = ensure_stone_doorway(tmp_path)
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    try:
        ui = gui.GuiRoot(base)
        session = GameSession(Party())
        scene = adventure.scene_for_session(session)
        scene["pages"][0]["art"] = str(doorway)
        page = MatteMenu(base, ui, connect(session), scene=scene)
        page.display()
        base.graphicsEngine.renderFrame()

        assert tuple(page.art_frame["frameSize"]) == pytest.approx(page.art_bounds)
        assert tuple(page.party_frame["frameSize"]) == pytest.approx(page.party_bounds)
        art_left, art_right, art_bottom, art_top = page.art_bounds
        card_bounds = page._art_card.getTightBounds()
        assert card_bounds[0].x >= art_left - 0.001
        assert card_bounds[1].x <= art_right + 0.001
        assert card_bounds[0].z >= art_bottom - 0.001
        assert card_bounds[1].z <= art_top + 0.001
        assert page._art_card is not None
        assert page._art_card.getTexture() is not None

        page.show_scene({"pages": [{"text": "A scene without a side hint."}]})
        assert tuple(page.art_frame["frameSize"]) == pytest.approx(page.art_bounds)
        assert tuple(page.party_frame["frameSize"]) == pytest.approx(page.party_bounds)
        assert page._art_card is None
    finally:
        if page is not None:
            page.destroy()
        base.destroy()