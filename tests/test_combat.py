import math
from types import SimpleNamespace

from direct.showbase.ShowBase import ShowBase
from direct.showbase.DirectObject import DirectObject
from direct.showbase.MessengerGlobal import messenger
import pytest
from panda3d.core import (GeomVertexReader, OrthographicLens, PerspectiveLens,
                          PNMImage, Point2, Point3, loadPrcFileData)

from client_support import connect
from model.character import Character
from model.game_session import GameSession
from model.party import Party
from rules import adventure
from rules.combat_spawning import nearest_tactical_distance, tactical_squares
from tools.generate_textures import ensure_textures
from ui import gui
from ui.pages.combat_page import CombatPage, GRID_SPAN


def make_client(position, empty=False):
    party = Party()
    characters = []
    if not empty:
        for index, model in enumerate(("fighter", "thief", "wizard", "cleric"), 1):
            character = Character()
            character.name = f"Test Adventurer {index}"
            character.model = model
            character.max_hp = 8
            party.members.append(character)
            characters.append(character)
    session = GameSession(party, area_id=adventure.FIRST_ROOM_ID, position=position)
    return connect(session, characters)


def test_combat_page_uses_placeholder_for_an_empty_party(tmp_path):
    textures = ensure_textures(tmp_path)
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    try:
        page = CombatPage(
            base, gui.GuiRoot(base), make_client((2, 1), empty=True),
            texture_paths=textures,
        )
        page.display()

        assert len(page._party_tokens) == 1
        assert page._party_tokens[0].getTag("combatant") == "Party"
        assert page._opponent_square is not None
        assert page._opponent_token.getTag("model") == "goblin_guard"
        assert "No party member selected" in page.member_label["text"]
    finally:
        if page is not None:
            page.destroy()
        base.destroy()


@pytest.mark.parametrize("position", [(2, 1), (3, 6)])
def test_combat_page_builds_tactical_view_and_releases_resources(tmp_path, position):
    textures = ensure_textures(tmp_path)
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    listener = DirectObject()
    try:
        ui = gui.GuiRoot(base)
        page = CombatPage(
            base, ui, make_client(position), texture_paths=textures,
        )
        page.display()
        lens = page._camera.node().getLens()
        assert page.viewport_widget.getParent() == page.viewport_frame
        assert page.viewport_widget.lens_type == "perspective"
        assert isinstance(lens, PerspectiveLens)
        assert lens.getAspectRatio() == pytest.approx(
            page._buffer.getXSize() / page._buffer.getYSize()
        )
        if lens.getAspectRatio() >= 1:
            assert lens.getFov().x == pytest.approx(55)
            assert lens.getFov().y < lens.getFov().x
        else:
            assert lens.getFov().y == pytest.approx(55)
            assert lens.getFov().x < lens.getFov().y
        assert page._camera.getP(base.render) == pytest.approx(-45)
        assert page._camera.getH(base.render) == pytest.approx(-25)
        forward = page._camera.getQuat(base.render).getForward()
        assert forward.y > 0
        assert forward.x > 0
        assert forward.z < 0
        camera_position = page._camera.getPos(base.render)
        center_x, center_y = page._cell_center(position)
        ground_distance = -camera_position.z / forward.z
        target_x, target_y = page._camera_target
        assert camera_position.x + forward.x * ground_distance == pytest.approx(
            target_x, abs=1e-4
        )
        assert camera_position.y + forward.y * ground_distance == pytest.approx(
            target_y, abs=1e-4
        )
        assert math.hypot(camera_position.x - target_x,
                          camera_position.y - target_y) == pytest.approx(
                              ground_distance * math.cos(math.radians(45))
                          )
        assert ground_distance == pytest.approx(
            GRID_SPAN / (2 * math.tan(math.radians(55 / 2)))
        )
        assert tuple(page._camera.getPos(base.render)) == pytest.approx(
            page._camera_position_for_target(page._camera_target)
        )

        def project_to_film(point):
            camera_point = page._camera.getRelativePoint(base.render, point)
            projected = Point2()
            assert lens.project(camera_point, projected)
            return projected

        def assert_active_cell_is_framed():
            half_tile = abs(page._cell_center((position[0] + 1, position[1]))[0] - center_x) / 2
            floor_corners = [
                Point3(center_x + half_tile * x_sign,
                       center_y + half_tile * y_sign, 0)
                for x_sign in (-1, 1) for y_sign in (-1, 1)
            ]
            assert all(
                -1 < projected.x < 1 and -1 < projected.y < 1
                for projected in map(project_to_film, floor_corners)
            )

        def assert_party_models_are_framed():
            for token in page._party_tokens:
                lower, upper = token.getTightBounds(base.render)
                corners = (
                    Point3(x, y, z)
                    for x in (lower.x, upper.x)
                    for y in (lower.y, upper.y)
                    for z in (lower.z, upper.z)
                )
                for projected in map(project_to_film, corners):
                    assert -1 < projected.x < 1 and -1 < projected.y < 1

        assert_active_cell_is_framed()
        assert_party_models_are_framed()

        def projected_height(point, height):
            bottom = project_to_film(point)
            top = project_to_film(Point3(point.x, point.y, point.z + height))
            return top.y - bottom.y

        near_point = camera_position + forward * (ground_distance - 4)
        far_point = camera_position + forward * (ground_distance + 4)
        near_point.z = far_point.z = 0
        assert projected_height(near_point, 2) > projected_height(far_point, 2)

        floor_count = sum(node.getName().startswith("floor-") for node in page._room.getChildren())
        assert floor_count == len(adventure.FIRST_ROOM_MAP.cells)
        assert len(page._party_tokens) == 4
        for token, model in zip(page._party_tokens, ("fighter", "thief", "wizard", "cleric")):
            assert token.getTag("model") == model
            assert not token.find("**/+GeomNode").isEmpty()
            assert token.getTightBounds()[1].z > token.getTightBounds()[0].z
            lower, upper = token.getTightBounds(base.render)
            center = Point3((lower.x + upper.x) / 2, (lower.y + upper.y) / 2, 0)
            bottom = project_to_film(Point3(center.x, center.y, lower.z))
            top = project_to_film(Point3(center.x, center.y, upper.z))
            assert top.y - bottom.y > .08
            assert -1 < bottom.y < 1 and -1 < top.y < 1
        assert len(set(page._party_spawn_squares)) == len(page._party_tokens)
        assert set(page._party_spawn_squares) <= tactical_squares(adventure.FIRST_ROOM_MAP)
        for token, square in zip(page._party_tokens, page._party_spawn_squares):
            assert tuple(token.getPos(base.render)) == pytest.approx(
                (*page._tactical_square_center(square), .02)
            )
            assert token.getH(base.render) == pytest.approx(
                page._heading_toward(square, page._opponent_square)
            )
        assert not page._opponent_token.isEmpty()
        assert page._opponent_token.getTag("model") == "goblin_guard"
        assert page._opponent_token.getTag("combatant") == "Test Guard"
        assert not page._opponent_token.find("**/+GeomNode").isEmpty()
        assert page._opponent_token.getScale(base.render).x == pytest.approx(
            page._party_tokens[0].getScale(base.render).x
        )
        opponent_square = page._opponent_square
        opponent_x, opponent_y = page._tactical_square_center(opponent_square)
        assert opponent_square in tactical_squares(adventure.FIRST_ROOM_MAP)
        assert opponent_square not in page._party_spawn_squares
        assert 5 <= nearest_tactical_distance(
            adventure.FIRST_ROOM_MAP, page._party_spawn_squares, opponent_square
        ) <= 10
        assert tuple(page._opponent_token.getPos(base.render)) == pytest.approx(
            (opponent_x, opponent_y, .02)
        )
        opponent_lower, opponent_upper = page._opponent_token.getTightBounds(base.render)
        fighter_lower, fighter_upper = page._party_tokens[0].getTightBounds(base.render)
        assert opponent_lower.z == pytest.approx(.02, abs=.002)
        assert (
            (opponent_upper.z - opponent_lower.z) / (fighter_upper.z - fighter_lower.z)
            == pytest.approx(.6, abs=.01)
        )
        opponent_geom = page._opponent_token.find("**/+GeomNode").node().getGeom(0)
        color_reader = GeomVertexReader(opponent_geom.getVertexData(), "color")
        opponent_colors = []
        while not color_reader.isAtEnd():
            opponent_colors.append(tuple(color_reader.getData4f()))
        assert any(g > r and g > b for r, g, b, _ in opponent_colors)
        assert any(r > g > b for r, g, b, _ in opponent_colors)
        assert "COMBAT TEST" in page.story_label["text"]
        left, right, _, _ = page.viewport_frame["frameSize"]
        text_left, text_right, _, _ = page.text_frame["frameSize"]
        assert (right - left) / (right - left + text_right - text_left) == pytest.approx(
            (5 ** .5 - 1) / 2
        )
        assert "Test Adventurer 1" in page.member_label["text"]

        floors = [node for node in page._room.getChildren()
                  if node.getName().startswith("floor-")]
        walls = [node for node in page._room.getChildren()
                 if node.getName().startswith("boundary-")]
        assert floors and walls
        floor_grid_values = []
        wall_grid_values = []
        for surface in floors:
            shader_input = surface.getShaderInput("floor_grid")
            floor_grid_values.append(shader_input.getVector().getX())
        for surface in walls:
            shader_input = surface.getShaderInput("floor_grid")
            wall_grid_values.append(shader_input.getVector().getX())
        assert floor_grid_values == [pytest.approx(1)] * len(floors)
        assert wall_grid_values == [pytest.approx(0)] * len(walls)
        assert CombatPage.FLOOR_GRID_ENABLED
        assert page._room.find("**/combat-grid").isEmpty()

        assert page._cutaway_walls
        assert {wall.getName().rsplit("-", 1)[-1] for wall in page._cutaway_walls} == {
            "south", "west",
        }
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

        page.set_actions([("Wait", lambda: None), ("Done", page.handle_back)])
        assert [button["text"] for button in page.buttons._items] == ["Wait", "Done"]
        page.set_actions([("Done", page.handle_back)])

        page._set_story("A very long combat message. " * 100)
        assert page.story_label["text_wordwrap"] > 0
        assert page.story_frame["canvasSize"][2] < page.story_frame["frameSize"][2]

        initial_ratio = page._buffer.getXSize() / page._buffer.getYSize()
        page._sync_layout(aspect=2.0)
        page.viewport_widget.sync_viewport()
        resized_ratio = page._buffer.getXSize() / page._buffer.getYSize()
        assert resized_ratio != pytest.approx(initial_ratio)
        lens = page._camera.node().getLens()
        assert lens.getAspectRatio() == pytest.approx(resized_ratio)
        assert lens.getFov().x == pytest.approx(55)
        assert lens.getFov().y < lens.getFov().x
        assert_active_cell_is_framed()
        assert_party_models_are_framed()

        page._sync_layout(aspect=.8)
        page.viewport_widget.sync_viewport()
        portrait_lens = page._camera.node().getLens()
        assert portrait_lens.getAspectRatio() == pytest.approx(
            page._buffer.getXSize() / page._buffer.getYSize()
        )
        assert portrait_lens.getAspectRatio() < 1
        assert portrait_lens.getFov().y == pytest.approx(55)
        assert portrait_lens.getFov().x < portrait_lens.getFov().y
        assert_active_cell_is_framed()
        assert_party_models_are_framed()
        assert page._framing_aspect == pytest.approx(portrait_lens.getAspectRatio())

        party = list(page._party)
        party[0] = SimpleNamespace(name=party[0].name)
        party[1] = SimpleNamespace(name=party[1].name, model="invalid")
        page._party = tuple(party)
        page._build_tokens()
        assert [token.getTag("model") for token in page._party_tokens[-4:]] == [
            "fighter", "fighter", "wizard", "cleric",
        ]

        page.destroy()
        page.destroy()
        assert page._buffer is None
        assert page._camera is None
        assert page._room.isEmpty()
        assert not base.taskMgr.hasTaskNamed(page._layout_task_name)
    finally:
        if page is not None:
            page.destroy()
        base.destroy()


@pytest.mark.parametrize("position", [(2, 1), (3, 6)])
def test_combat_camera_pan_prefers_walkable_floor_near_party(tmp_path, position):
    textures = ensure_textures(tmp_path)
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    try:
        page = CombatPage(base, gui.GuiRoot(base), make_client(position),
                          texture_paths=textures)
        selected_target = page._camera_target
        party_target = page._cell_center(position)

        page._set_camera_target(party_target)
        centered_coverage = page._visible_map_area()
        page._set_camera_target(selected_target)
        selected_coverage = page._visible_map_area()

        assert selected_coverage >= centered_coverage
        assert page._camera_target_is_framed(selected_target)
        if position == (2, 1):
            assert selected_coverage > centered_coverage + .01
        else:
            assert math.dist(selected_target, party_target) <= 10
    finally:
        if page is not None:
            page.destroy()
        base.destroy()


def test_combat_camera_scores_only_actual_walkable_cells(tmp_path):
    textures = ensure_textures(tmp_path)
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    try:
        page = CombatPage(base, gui.GuiRoot(base), make_client((2, 1)),
                          texture_paths=textures)
        page._set_camera_target(page._cell_center((2, 4)))
        left = SimpleNamespace(position=(1, 4))
        right = SimpleNamespace(position=(3, 4))
        missing_middle = page._visible_map_area((left, right))
        continuous_row = page._visible_map_area((left, SimpleNamespace(position=(2, 4)), right))
        assert continuous_row > missing_middle
    finally:
        if page is not None:
            page.destroy()
        base.destroy()


def test_combat_camera_falls_back_to_party_center_when_view_is_too_narrow(tmp_path):
    textures = ensure_textures(tmp_path)
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    try:
        page = CombatPage(base, gui.GuiRoot(base), make_client((2, 1)),
                          texture_paths=textures)
        party_target = page._cell_center(page._position)
        page._camera.node().getLens().setFov(5, 5)
        assert page._choose_camera_target() == party_target
    finally:
        if page is not None:
            page.destroy()
        base.destroy()


def test_combat_background_floor_covers_outside_map_without_grid(tmp_path):
    textures = ensure_textures(tmp_path)
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    try:
        page = CombatPage(base, gui.GuiRoot(base), make_client((2, 1)),
                          texture_paths=textures)
        background = page._background_floor
        grid_input = background.getShaderInput("floor_grid")
        assert grid_input.getVector().getX() == pytest.approx(0)

        half_tile = adventure.FIRST_ROOM_MAP.cell_size_feet / 2
        map_max_x = max((cell.x - 1) * adventure.FIRST_ROOM_MAP.cell_size_feet - half_tile
                        for cell in adventure.FIRST_ROOM_MAP.cells) + half_tile
        sample = Point3(map_max_x + adventure.FIRST_ROOM_MAP.cell_size_feet,
                        page._cell_center((2, 1))[1], -.05)
        camera = page._camera
        camera.setPos(sample.x, sample.y, 20)
        camera.setHpr(0, -90, 0)
        lens = OrthographicLens()
        lens.setFilmSize(20, 20)
        lens.setNearFar(1, 200)
        lens.setAspectRatio(page._buffer.getXSize() / page._buffer.getYSize())
        camera.node().setLens(lens)

        for node in page._room.getChildren():
            if node != background and node.getName() != "exploration-lights":
                node.hide()

        def capture_center():
            base.graphicsEngine.renderFrame()
            base.graphicsEngine.renderFrame()
            image = PNMImage()
            assert page._buffer.getScreenshot(image)
            return image.getXel(image.getXSize() // 2, image.getYSize() // 2)

        floor_pixel = capture_center()
        background.hide()
        sky_pixel = capture_center()
        assert max(abs(floor - sky) for floor, sky in zip(floor_pixel, sky_pixel)) > .1
    finally:
        if page is not None:
            page.destroy()
        base.destroy()


def test_combat_floor_material_grid_tracks_tile_edges_and_midpoints(tmp_path):
    textures = ensure_textures(tmp_path)
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    try:
        page = CombatPage(base, gui.GuiRoot(base), make_client((2, 1)),
                          texture_paths=textures)
        floor = next(node for node in page._room.getChildren()
                     if node.getName().startswith("floor-"))
        center = floor.getPos(base.render)
        for node in page._room.getChildren():
            if node != floor:
                node.hide()

        camera = page._camera
        camera.setPos(center.x, center.y, 20)
        camera.setHpr(0, -90, 0)
        lens = OrthographicLens()
        lens.setFilmSize(14, 14)
        lens.setNearFar(1, 200)
        lens.setAspectRatio(page._buffer.getXSize() / page._buffer.getYSize())
        camera.node().setLens(lens)

        geom_data = floor.node().getGeom(0).getVertexData()
        vertices = GeomVertexReader(geom_data, "vertex")
        texcoords = GeomVertexReader(geom_data, "texcoord")
        corners = {}
        while not vertices.isAtEnd():
            vertex = vertices.getData3f()
            texcoord = texcoords.getData2f()
            corners[round(texcoord.x), round(texcoord.y)] = Point3(vertex)

        def pixel_position(u, v, image):
            if u + v <= 1:
                local = (corners[0, 0] * (1 - u - v) + corners[1, 0] * u
                         + corners[0, 1] * v)
            else:
                local = (corners[1, 1] * (u + v - 1) + corners[1, 0] * (1 - v)
                         + corners[0, 1] * (1 - u))
            world = floor.getMat(base.render).xformPoint(local)
            camera_point = camera.getRelativePoint(base.render, world)
            projected = Point2()
            assert lens.project(camera_point, projected)
            x = round((projected.x + 1) * .5 * (image.getXSize() - 1))
            y = round((projected.y + 1) * .5 * (image.getYSize() - 1))
            return x, y

        def capture_grid(enabled):
            floor.setShaderInput("floor_grid", float(enabled))
            base.graphicsEngine.renderFrame()
            base.graphicsEngine.renderFrame()
            image = PNMImage()
            assert page._buffer.getScreenshot(image)
            return image

        without_grid = capture_grid(False)
        with_grid = capture_grid(True)
        line_points = ([(u, v) for u in (.004, .5, .996) for v in (.25, .75)]
                       + [(u, v) for v in (.004, .5, .996) for u in (.25, .75)])
        interior_points = [(u, v) for u in (.25, .75) for v in (.25, .75)]

        def pixel_delta(point):
            center_x, center_y = pixel_position(*point, with_grid)
            return max(
                abs(a - b)
                for x in range(max(0, center_x - 6), min(with_grid.getXSize(), center_x + 7))
                for y in range(max(0, center_y - 6), min(with_grid.getYSize(), center_y + 7))
                for a, b in zip(without_grid.getXel(x, y), with_grid.getXel(x, y))
            )

        line_deltas = [pixel_delta(point) for point in line_points]
        interior_deltas = [pixel_delta(point) for point in interior_points]
        missed_lines = [(point, delta) for point, delta in zip(line_points, line_deltas)
                        if delta <= .02]
        assert not missed_lines, missed_lines
        assert all(delta < .03 for delta in interior_deltas), interior_deltas
    finally:
        if page is not None:
            page.destroy()
        base.destroy()


def test_combat_selection_and_empty_party_are_safe(tmp_path):
    textures = ensure_textures(tmp_path)
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    try:
        page = CombatPage(
            base, gui.GuiRoot(base), make_client((2, 1), empty=True),
            texture_paths=textures,
        )
        page.display()
        assert "No party" in page.member_label["text"]
        page._party = tuple(
            SimpleNamespace(name=f"Test Adventurer {index}") for index in (1, 2)
        )
        page._refresh_member_details()
        assert "Test Adventurer 1" in page.member_label["text"]
        messenger.send("arrow_down")
        assert "Test Adventurer 2" in page.member_label["text"]
        page._party = (SimpleNamespace(name="Nameless"),)
        page._refresh_member_details()
        assert "Nameless" in page.member_label["text"]
        assert "AC" in page.member_label["text"]
        page._party = ()
        page._refresh_member_details()
        messenger.send("arrow_up")
        messenger.send("arrow_down")
        assert "No party" in page.member_label["text"]
        assert len(page.buttons._items) == 1
    finally:
        if page is not None:
            page.destroy()
            page.destroy()
        base.destroy()