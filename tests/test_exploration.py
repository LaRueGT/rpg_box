from direct.showbase.ShowBase import ShowBase
import pytest
from panda3d.core import GeomVertexReader, PNMImage, loadPrcFileData

from model.game_session import GameSession
from model.party import Party
from rules import adventure
from tools.generate_textures import ensure_textures
from ui import gui
from ui.pages.exploration_page import (
    EYE_HEIGHT,
    ROOM_SIZE,
    SKY_BLUE,
    TILE_SIZE,
    ExplorationPage,
)


def test_exploration_page_renders_room_and_releases_viewport(tmp_path):
    textures = ensure_textures(tmp_path)
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    try:
        ui = gui.GuiRoot(base)
        session = GameSession(Party())
        session.area_id = adventure.FIRST_ROOM_ID
        session.position = adventure.FIRST_ROOM_START
        page = ExplorationPage(
            base, ui, session, scene=adventure.scene_for_session(session),
            texture_paths=textures,
        )
        output_count = base.graphicsEngine.getNumWindows()
        page.display()
        base.graphicsEngine.renderFrame()

        rendered = PNMImage()
        assert page._buffer.getScreenshot(rendered)
        sample_x = page._buffer.getXSize() - 12
        sample_y = page._buffer.getYSize() // 2
        right_edge_pixel = tuple(rendered.getXel(sample_x, sample_y)) + (
            rendered.getAlpha(sample_x, sample_y),
        )
        assert max(abs(actual - expected) for actual, expected in
                   zip(right_edge_pixel, SKY_BLUE)) > .03

        surfaces = list(page._room.getChildren())
        assert len(surfaces) == 8
        floor_positions = {
            tuple(round(value) for value in surface.getPos(page._room))
            for surface in surfaces if surface.getName().startswith("floor-")
        }
        wall_positions = {
            tuple(round(value) for value in surface.getPos(page._room))
            for surface in surfaces if surface.getName().startswith("wall-")
        }
        assert floor_positions == {
            (-TILE_SIZE / 2, -TILE_SIZE / 2, 0),
            (-TILE_SIZE / 2, TILE_SIZE / 2, 0),
            (TILE_SIZE / 2, -TILE_SIZE / 2, 0),
            (TILE_SIZE / 2, TILE_SIZE / 2, 0),
        }
        assert wall_positions == {
            (0, -ROOM_SIZE / 2, 0),
            (0, ROOM_SIZE / 2, 0),
            (-ROOM_SIZE / 2, 0, 0),
            (ROOM_SIZE / 2, 0, 0),
        }
        assert page._buffer.getXSize() > 0
        assert page._buffer.getYSize() == 480
        assert page._buffer.getXSize() & (page._buffer.getXSize() - 1)
        viewport_ratio = page._buffer.getXSize() / page._buffer.getYSize()
        art_left, art_right, art_bottom, art_top = page.art_frame["frameSize"]
        panel_ratio = (art_right - art_left) / (art_top - art_bottom)
        assert abs(viewport_ratio - panel_ratio) < .01
        assert page._camera.node().getLens().getAspectRatio() == pytest.approx(viewport_ratio)
        assert page._viewport_texture.getXSize() >= page._buffer.getXSize()
        geom = page._art_card.find("**/+GeomNode").node().getGeom(0)
        texcoords = GeomVertexReader(geom.getVertexData(), "texcoord")
        u_values = []
        while not texcoords.isAtEnd():
            u_values.append(texcoords.getData2f().x)
        assert max(u_values) == pytest.approx(
            page._buffer.getXSize() / page._viewport_texture.getXSize()
        )
        assert tuple(round(value, 3) for value in page._art_card.getTightBounds()[0]) == (
            round(art_left, 3), 0.0, round(art_bottom, 3),
        )
        assert tuple(round(value, 3) for value in page._art_card.getTightBounds()[1]) == (
            round(art_right, 3), 0.0, round(art_top, 3),
        )
        assert all(abs(actual - expected) < .001 for actual, expected in
                   zip(page._buffer.getClearColor(), SKY_BLUE))
        assert page._art_card.getTexture() == page._viewport_texture
        assert tuple(round(value, 2) for value in page._camera.getPos(base.render)) == (
            -TILE_SIZE / 2, -TILE_SIZE / 2, EYE_HEIGHT,
        )
        assert abs(page._camera.getH(base.render)) < .001
        assert output_count == base.graphicsEngine.getNumWindows() - 1
    finally:
        if page is not None:
            page.destroy()
        base.destroy()

    assert page._buffer is None
    assert page._camera is None
    assert page._room.isEmpty()