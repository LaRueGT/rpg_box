from types import SimpleNamespace

from direct.showbase.ShowBase import ShowBase
from direct.showbase.DirectObject import DirectObject
import pytest
from panda3d.core import GeomVertexReader, OrthographicLens, loadPrcFileData

from model.game_session import GameSession
from model.party import Party
from rules import adventure
from tools.generate_textures import ensure_textures
from ui import gui
from ui.pages.combat_page import CombatPage


def make_session(position):
    party = Party()
    party.members.extend(
        SimpleNamespace(name=f"Test Adventurer {index}", armor_class=12,
                        current_hp=8, max_hp=8, model=model)
        for index, model in enumerate(("fighter", "thief", "wizard", "cleric"), 1)
    )
    return GameSession(party, area_id=adventure.FIRST_ROOM_ID, position=position)


@pytest.mark.parametrize("position", [(2, 1), (3, 6)])
def test_combat_page_builds_tactical_view_and_releases_resources(tmp_path, position):
    textures = ensure_textures(tmp_path)
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    listener = DirectObject()
    try:
        ui = gui.GuiRoot(base)
        session = make_session(position)
        page = CombatPage(
            base, ui, session, scene=adventure.scene_for_session(session),
            texture_paths=textures,
        )
        page.display()
        lens = page._camera.node().getLens()
        assert page.viewport_widget.getParent() == page.art_frame
        assert page.viewport_widget.lens_type == "orthographic"
        assert isinstance(lens, OrthographicLens)
        film_width, film_height = lens.getFilmSize()
        assert film_height == pytest.approx(24)
        assert film_width / film_height == pytest.approx(
            page._buffer.getXSize() / page._buffer.getYSize()
        )
        assert page._camera.getP(base.render) == pytest.approx(-60)
        assert page._camera.getH(base.render) == pytest.approx(0)
        forward = page._camera.getQuat(base.render).getForward()
        assert forward.y > 0
        assert forward.z < 0
        camera_position = page._camera.getPos(base.render)
        center_x, center_y = page._cell_center(position)
        ground_distance = -camera_position.z / forward.z
        assert camera_position.x + forward.x * ground_distance == pytest.approx(center_x)
        assert camera_position.y + forward.y * ground_distance == pytest.approx(center_y)
        assert tuple(page._camera.getPos(base.render)) == pytest.approx(
            page._combat_camera_position(position)
        )

        floor_count = sum(node.getName().startswith("floor-") for node in page._room.getChildren())
        assert floor_count == len(adventure.FIRST_ROOM_MAP.cells)
        assert len(page._party_tokens) == 4
        for token, model in zip(page._party_tokens, ("fighter", "thief", "wizard", "cleric")):
            assert token.getTag("model") == model
            assert not token.find("**/+GeomNode").isEmpty()
            assert token.getTightBounds()[1].z > token.getTightBounds()[0].z
        assert not page._opponent_token.isEmpty()
        assert "COMBAT TEST" in page.story_label["text"]

        grid = page._grid.node().getGeom(0)
        reader = GeomVertexReader(grid.getVertexData(), "vertex")
        coordinates = []
        while not reader.isAtEnd():
            point = reader.getData3f()
            coordinates.append((point.x, point.y))
        assert coordinates
        assert all(value / 5 == pytest.approx(round(value / 5))
                   for point in coordinates for value in point)
        x_values = sorted({point[0] for point in coordinates})
        assert any(right - left == pytest.approx(5)
                   for left, right in zip(x_values, x_values[1:]))

        assert page._cutaway_walls
        assert all(wall.hasTransparency() for wall in page._cutaway_walls)
        assert all(wall.getScale().z == pytest.approx(.5) for wall in page._cutaway_walls)
        assert all(wall.getShaderInput("surface_alpha") for wall in page._cutaway_walls)
        rear_walls = [wall for wall in page._room.getChildren()
                      if wall.getName().startswith("boundary-") and "-north" in wall.getName()]
        assert rear_walls and all(not wall.hasTransparency() for wall in rear_walls)

        received = []
        listener.accept("combat_done", lambda: received.append(True))
        done = next(button for button in page.buttons._items if button["text"] == "Done")
        done["command"](*done["extraArgs"])
        assert received == [True]

        del session.party.members[0].model
        session.party.members[1].model = "invalid"
        page._build_tokens()
        assert [token.getTag("model") for token in page._party_tokens[-4:]] == [
            "fighter", "fighter", "wizard", "cleric",
        ]

        page.destroy()
        assert page._buffer is None
        assert page._camera is None
        assert page._room.isEmpty()
    finally:
        listener.ignoreAll()
        if page is not None:
            page.destroy()
        base.destroy()