from direct.showbase.ShowBase import ShowBase
from panda3d.core import loadPrcFileData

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
        viewport_ratio = page._buffer.getXSize() / page._buffer.getYSize()
        panel_ratio = ((page.divider - .10 - page.page_left - .12) / .76)
        assert abs(viewport_ratio - panel_ratio) < .01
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