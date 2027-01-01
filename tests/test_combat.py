from types import SimpleNamespace

from direct.showbase.ShowBase import ShowBase
from direct.showbase.DirectObject import DirectObject
from direct.showbase.MessengerGlobal import messenger
import pytest
from panda3d.core import (GeomVertexReader, OrthographicLens,
                          PNMImage, Point2, Point3, TransparencyAttrib,
                          loadPrcFileData)

from client_support import connect
from model.character import Character
from model.game_session import GameSession
from model.party import Party
from rules import adventure
from rules.combat_spawning import (
    MAX_ENEMY_DISTANCE,
    MIN_ENEMY_DISTANCE,
    nearest_tactical_distance,
    tactical_squares,
)
from tools.generate_textures import ensure_textures
from ui import gui
from ui.gui import DEBUG_SNAP_PAD
from ui.pages.combat_page import (
    CAMERA_DISTANCE,
    CAMERA_FAR,
    CAMERA_NEAR,
    CAMERA_PAN_STEP,
    CAMERA_ZOOM_STEP,
    COMBAT_WALL_HEIGHT,
    COMBAT_WALL_THICKNESS,
    CUTAWAY_ALPHA,
    CombatPage,
    GRID_SIZE,
    GRID_SPAN,
    SHEAR_X,
    SHEAR_Y,
)
from ui.pages.matte_menu_page import MatteMenu


def _debug_text_bottom(base, label):
    text = label.component("text0")
    scale = text.getScale()
    scale_z = scale[1] if isinstance(scale, tuple) else float(scale.z)
    return label.getZ(base.render2d) + text.textNode.getBottom() * scale_z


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
        active = next(
            combatant for combatant in page._combat.combatants
            if combatant.id == page._combat.active_combatant_id
        )
        assert active.name in page.member_label["text"]
        assert "AC" in page.member_label["text"]
        assert "HP" in page.member_label["text"]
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
        assert page.viewport_widget.lens_type == "orthographic"
        assert isinstance(lens, OrthographicLens)
        assert lens.getNear() == pytest.approx(CAMERA_NEAR)
        assert lens.getFar() == pytest.approx(CAMERA_FAR)
        assert lens.getAspectRatio() == pytest.approx(
            page._buffer.getXSize() / page._buffer.getYSize()
        )
        film_width, film_height = lens.getFilmSize()
        if lens.getAspectRatio() >= 1:
            assert film_width == pytest.approx(GRID_SPAN)
            assert film_height < film_width
        else:
            assert film_height == pytest.approx(GRID_SPAN)
            assert film_width < film_height
        assert page._camera.getP(base.render) == pytest.approx(-90)
        assert page._camera.getH(base.render) == pytest.approx(0)
        assert page._camera.getR(base.render) == pytest.approx(0)
        forward = page._camera.getQuat(base.render).getForward()
        assert forward.x == pytest.approx(0, abs=1e-5)
        assert forward.y == pytest.approx(0, abs=1e-5)
        assert forward.z < 0
        camera_position = page._camera.getPos(base.render)
        target_x, target_y = page._camera_target
        assert camera_position.x == pytest.approx(target_x, abs=1e-4)
        assert camera_position.y == pytest.approx(target_y, abs=1e-4)
        assert camera_position.z == pytest.approx(CAMERA_DISTANCE)
        assert tuple(page._camera.getPos(base.render)) == pytest.approx(
            page._camera_position_for_target(page._camera_target)
        )

        def project_to_film(point):
            camera_point = page._camera.getRelativePoint(base.render, point)
            projected = Point2()
            current_lens = page._camera.node().getLens()
            assert current_lens.project(camera_point, projected)
            return projected

        def assert_active_turn_is_presented():
            token = page._active_token()
            assert token is not None
            position_xy = token.getPos(base.render)
            assert page._camera_target == pytest.approx((position_xy.x, position_xy.y))
            assert page._turn_box is not None and not page._turn_box.isEmpty()
            assert page._turn_box.getParent() == page._room
            assert tuple(page._turn_box.getHpr()) == pytest.approx((0, 0, 0))
            assert tuple(page._turn_box.getScale()) == pytest.approx((1, 1, 1))
            box_lower, box_upper = page._turn_box.getTightBounds(base.render)
            assert box_upper.z - box_lower.z == pytest.approx(0, abs=1e-4)
            assert token.getR() == pytest.approx(0)
            assert token.getP() == pytest.approx(0)
            assert token.getParent().getP() == pytest.approx(-60)
            if page._turn_box is not None:
                page._turn_box.hide()
            lower, upper = token.getTightBounds(base.render)
            if page._turn_box is not None:
                page._turn_box.show()
            corners = (
                Point3(x, y, z)
                for x in (lower.x, upper.x)
                for y in (lower.y, upper.y)
                for z in (lower.z, upper.z)
            )
            for projected in map(project_to_film, corners):
                assert -1 < projected.x < 1 and -1 < projected.y < 1

        assert_active_turn_is_presented()

        def projected_height(point, height):
            bottom = project_to_film(point)
            top = project_to_film(Point3(point.x, point.y, point.z + height))
            return top.y - bottom.y

        floor_origin = Point3(target_x, target_y, 0)
        raised = Point3(target_x, target_y, 2)
        floor_proj = project_to_film(floor_origin)
        raised_proj = project_to_film(raised)
        sheared_floor = project_to_film(
            Point3(target_x + SHEAR_X * 2, target_y + SHEAR_Y * 2, 0)
        )
        assert raised_proj.x == pytest.approx(sheared_floor.x, abs=1e-4)
        assert raised_proj.y == pytest.approx(sheared_floor.y, abs=1e-4)
        assert raised_proj.x > floor_proj.x
        assert raised_proj.y > floor_proj.y

        framed_target = page._camera_target
        tile_center = page._cell_center(position)
        page._set_camera_target(tile_center)
        half_tile = 5
        tile_corners = [
            project_to_film(Point3(tile_center[0] + x, tile_center[1] + y, 0))
            for x, y in ((-half_tile, -half_tile), (half_tile, -half_tile),
                         (half_tile, half_tile), (-half_tile, half_tile))
        ]
        assert tile_corners[0].y == pytest.approx(tile_corners[1].y, abs=1e-4)
        assert tile_corners[2].y == pytest.approx(tile_corners[3].y, abs=1e-4)
        assert tile_corners[0].x == pytest.approx(tile_corners[3].x, abs=1e-4)
        assert tile_corners[1].x == pytest.approx(tile_corners[2].x, abs=1e-4)
        page._set_camera_target(framed_target)

        near_point = Point3(target_x, target_y - 4, 0)
        far_point = Point3(target_x, target_y + 4, 0)
        assert projected_height(near_point, 2) == pytest.approx(
            projected_height(far_point, 2), abs=1e-4
        )

        floor_count = sum(node.getName().startswith("floor-") for node in page._room.getChildren())
        assert floor_count == len(adventure.FIRST_ROOM_MAP.cells)
        chest_min, chest_max = page._room.find("**/treasure-chest").getTightBounds(page._room)
        stall = page._room.find("**/market-stall")
        assert (chest_min.x + chest_max.x) / 2 == pytest.approx(1.5 * GRID_SIZE * 3 + GRID_SIZE)
        assert (chest_min.y + chest_max.y) / 2 == pytest.approx(4.5 * GRID_SIZE * 3 + GRID_SIZE)
        assert tuple(stall.getPos())[:2] == pytest.approx(
            (1.5 * GRID_SIZE * 3 + GRID_SIZE, 10.5 * GRID_SIZE * 3 + GRID_SIZE)
        )
        assert len(page._party_tokens) == 4
        for token, model in zip(page._party_tokens, ("fighter", "thief", "wizard", "cleric")):
            assert token.getTag("model") == model
            assert not token.find("**/+GeomNode").isEmpty()
            token_lower, token_upper = token.getTightBounds(base.render)
            assert token_upper.z - token_lower.z > .4
            assert token.getScale().z == pytest.approx(token.getScale().x * 1.2)
            assert token.getParent().getP() == pytest.approx(-60)
        active_token = page._active_token()
        assert active_token is not None
        lower, upper = active_token.getTightBounds(base.render)
        sprite_corners = [
            project_to_film(Point3(x, y, (lower.z + upper.z) / 2))
            for x in (lower.x, upper.x)
            for y in (lower.y, upper.y)
        ]
        film_xs = [corner.x for corner in sprite_corners]
        film_ys = [corner.y for corner in sprite_corners]
        assert max(film_xs) - min(film_xs) > .04
        assert max(film_ys) - min(film_ys) > .04
        assert all(-1 < corner.x < 1 and -1 < corner.y < 1 for corner in sprite_corners)
        assert len(set(page._party_spawn_squares)) == len(page._party_tokens)
        assert set(page._party_spawn_squares) <= tactical_squares(adventure.FIRST_ROOM_MAP)
        for token, square in zip(page._party_tokens, page._party_spawn_squares):
            token_center = page._tactical_square_center(square)
            assert tuple(token.getPos(base.render))[:2] == pytest.approx(token_center)
            token_lower, _token_upper = token.getTightBounds(base.render)
            assert token_lower.z == pytest.approx(.02, abs=1e-3)
            assert token.getH() == pytest.approx(
                page._heading_toward(square, page._opponent_square)
            )
        assert not page._opponent_token.isEmpty()
        assert page._opponent_token.getTag("model") == "goblin_guard"
        assert page._opponent_token.getTag("combatant") == "Test Guard"
        assert not page._opponent_token.find("**/+GeomNode").isEmpty()
        assert tuple(page._opponent_token.getScale()) == pytest.approx(
            tuple(page._party_tokens[0].getScale())
        )
        opponent_square = page._opponent_square
        opponent_x, opponent_y = page._tactical_square_center(opponent_square)
        assert opponent_square in tactical_squares(adventure.FIRST_ROOM_MAP)
        assert opponent_square not in page._party_spawn_squares
        assert MIN_ENEMY_DISTANCE <= nearest_tactical_distance(
            adventure.FIRST_ROOM_MAP, page._party_spawn_squares, opponent_square
        ) <= MAX_ENEMY_DISTANCE
        assert tuple(page._opponent_token.getPos(base.render))[:2] == pytest.approx(
            (opponent_x, opponent_y)
        )
        if page._turn_box is not None:
            page._turn_box.hide()
        opponent_lower, opponent_upper = page._opponent_token.getTightBounds(
            page._opponent_token
        )
        fighter_lower, fighter_upper = page._party_tokens[0].getTightBounds(
            page._party_tokens[0]
        )
        if page._turn_box is not None:
            page._turn_box.show()
        opponent_ground, _opponent_top = page._opponent_token.getTightBounds(base.render)
        assert opponent_ground.z == pytest.approx(.02, abs=1e-3)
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
        assert "story_frame" not in page.widgets
        left, right, _, _ = page.viewport_frame["frameSize"]
        party_left, party_right, party_bottom, party_top = page.party_frame["frameSize"]
        assert (right - left) / (right - left + party_right - party_left) == pytest.approx(
            (5 ** .5 - 1) / 2
        )
        exploration = MatteMenu.layout_for_aspect(base.getAspectRatio())
        assert party_top == pytest.approx(exploration["party_bounds"][3])
        assert party_bottom == pytest.approx(exploration["debug_bounds"][2])
        debug_bottom = page.debug_frame["frameSize"][2]
        debug_top = page.debug_frame["frameSize"][3]
        assert debug_bottom == pytest.approx(exploration["debug_bounds"][2])
        assert debug_top == pytest.approx(exploration["debug_bounds"][3])
        active = next(
            combatant for combatant in page._combat.combatants
            if combatant.id == page._combat.active_combatant_id
        )
        assert active.name in page.member_label["text"]
        if active.armor_class is not None:
            assert f"AC {active.armor_class}" in page.member_label["text"]
        if active.current_hp is not None and active.max_hp is not None:
            assert f"HP {active.current_hp}/{active.max_hp}" in page.member_label["text"]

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

        cutaway_names = {wall.getName() for wall in page._cutaway_walls}
        assert cutaway_names <= {wall.getName() for wall in walls}
        assert len(page._cutaway_walls) < len(walls)
        sample_wall = next(
            wall for wall in walls if wall.getName() not in cutaway_names
        )
        wall_lower, wall_upper = sample_wall.getTightBounds(base.render)
        assert wall_lower.z == pytest.approx(0, abs=1e-4)
        assert wall_upper.z == pytest.approx(COMBAT_WALL_HEIGHT, abs=1e-4)
        assert COMBAT_WALL_HEIGHT == pytest.approx(1.0 * GRID_SIZE)
        assert COMBAT_WALL_HEIGHT <= GRID_SIZE
        assert 10 <= GRID_SPAN / GRID_SIZE <= 12
        wall_size = (
            wall_upper.x - wall_lower.x,
            wall_upper.y - wall_lower.y,
        )
        assert min(wall_size) == pytest.approx(COMBAT_WALL_THICKNESS, abs=1e-4)
        top_face = sample_wall.find("**/*-top")
        front_face = sample_wall.find("**/*-front")
        west_face = sample_wall.find("**/*-left")
        assert top_face.getColor()[0] > front_face.getColor()[0] > west_face.getColor()[0]
        for wall in walls:
            if wall.getName() in cutaway_names:
                assert wall.hasTransparency()
                assert wall.getTransparency() == TransparencyAttrib.MAlpha
                assert wall.getColorScale()[3] == pytest.approx(CUTAWAY_ALPHA, abs=1e-3)
            else:
                assert not wall.hasTransparency()
                assert wall.getColorScale()[3] == pytest.approx(1.0)

        received = []
        listener.accept("combat_done", lambda: received.append(True))
        done = next(button for button in page.buttons._items if button["text"] == "Done")
        done["command"](*done["extraArgs"])
        assert received == [True]

        page.set_actions([("Wait", lambda: None), ("Done", page.handle_back)])
        assert [button["text"] for button in page.buttons._items] == ["Wait", "Done"]
        page.set_actions([("Done", page.handle_back)])

        initial_ratio = page._buffer.getXSize() / page._buffer.getYSize()
        page._sync_layout(aspect=2.0)
        page.viewport_widget.sync_viewport()
        resized_ratio = page._buffer.getXSize() / page._buffer.getYSize()
        assert resized_ratio != pytest.approx(initial_ratio)
        lens = page._camera.node().getLens()
        assert lens.getAspectRatio() == pytest.approx(resized_ratio)
        film_width, film_height = lens.getFilmSize()
        assert film_width == pytest.approx(GRID_SPAN)
        assert film_height < film_width
        assert_active_turn_is_presented()

        page._sync_layout(aspect=.8)
        page.viewport_widget.sync_viewport()
        portrait_lens = page._camera.node().getLens()
        assert portrait_lens.getAspectRatio() == pytest.approx(
            page._buffer.getXSize() / page._buffer.getYSize()
        )
        assert portrait_lens.getAspectRatio() < 1
        portrait_width, portrait_height = portrait_lens.getFilmSize()
        assert portrait_height == pytest.approx(GRID_SPAN)
        assert portrait_width < portrait_height
        assert portrait_lens.getNear() == pytest.approx(CAMERA_NEAR)
        assert portrait_lens.getFar() == pytest.approx(CAMERA_FAR)
        assert_active_turn_is_presented()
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


def test_combat_camera_pan_moves_focus_and_zoom_changes_film_size(tmp_path):
    textures = ensure_textures(tmp_path)
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    try:
        page = CombatPage(base, gui.GuiRoot(base), make_client((2, 1)),
                          texture_paths=textures)
        page.display()
        start_target = page._camera_target
        start_pos = tuple(page._camera.getPos(base.render))
        start_z = page._camera.getZ(base.render)
        start_film = tuple(page._camera.node().getLens().getFilmSize())

        page._pan_camera_focus(CAMERA_PAN_STEP, -CAMERA_PAN_STEP)
        assert page._camera_target == pytest.approx(
            (start_target[0] + CAMERA_PAN_STEP, start_target[1] - CAMERA_PAN_STEP)
        )
        panned_pos = page._camera.getPos(base.render)
        assert panned_pos.x == pytest.approx(start_pos[0] + CAMERA_PAN_STEP)
        assert panned_pos.y == pytest.approx(start_pos[1] - CAMERA_PAN_STEP)
        assert panned_pos.z == pytest.approx(start_z)
        assert tuple(page._camera.getHpr(base.render)) == pytest.approx((0, -90, 0))
        assert tuple(page._camera.node().getLens().getFilmSize()) == pytest.approx(
            start_film
        )

        page._zoom_camera_film(1 / CAMERA_ZOOM_STEP)
        zoomed_film = page._camera.node().getLens().getFilmSize()
        assert zoomed_film[0] == pytest.approx(start_film[0] / CAMERA_ZOOM_STEP)
        assert zoomed_film[1] == pytest.approx(start_film[1] / CAMERA_ZOOM_STEP)
        assert page._camera.getZ(base.render) == pytest.approx(start_z)
        assert tuple(page._camera.getPos(base.render)) == pytest.approx(
            (panned_pos.x, panned_pos.y, panned_pos.z)
        )
        assert page._camera.node().getLens().getNear() == pytest.approx(CAMERA_NEAR)
        assert page._camera.node().getLens().getFar() == pytest.approx(CAMERA_FAR)
    finally:
        if page is not None:
            page.destroy()
        base.destroy()


@pytest.mark.parametrize("position", [(2, 1), (3, 6)])
def test_combat_camera_centers_on_the_active_combatant(tmp_path, position):
    textures = ensure_textures(tmp_path)
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    try:
        page = CombatPage(base, gui.GuiRoot(base), make_client(position),
                          texture_paths=textures)
        page.display()
        token = page._active_token()
        token_pos = token.getPos(base.render)
        assert page._camera_target == pytest.approx((token_pos.x, token_pos.y))
        first_id = page._combat.active_combatant_id
        page.handle_act()
        assert page._combat.active_combatant_id != first_id
        next_token = page._active_token()
        next_pos = next_token.getPos(base.render)
        assert page._camera_target == pytest.approx((next_pos.x, next_pos.y))
        assert page._turn_box.getParent() == page._room
        box_lower, box_upper = page._turn_box.getTightBounds(base.render)
        assert box_upper.z - box_lower.z == pytest.approx(0, abs=1e-4)
        next_square = next(
            combatant.square for combatant in page._combat.combatants
            if combatant.id == page._combat.active_combatant_id
        )
        next_center = page._tactical_square_center(next_square)
        assert (box_lower.x + box_upper.x) / 2 == pytest.approx(next_center[0], abs=1e-3)
        assert (box_lower.y + box_upper.y) / 2 == pytest.approx(next_center[1], abs=1e-3)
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


def test_combat_debug_panel_and_test_buttons_follow_initiative(tmp_path):
    textures = ensure_textures(tmp_path)
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    listener = DirectObject()
    try:
        ui = gui.GuiRoot(base, test_mode=True)
        page = CombatPage(base, ui, make_client((2, 1)), texture_paths=textures)
        page.display()

        assert not page.debug_frame.isHidden()
        assert not page.act_button.isHidden()
        assert not page.end_combat_button.isHidden()
        assert page.act_button.getParent() == ui.base_frame
        assert page.end_combat_button.getParent() == ui.base_frame
        done = page.buttons._items[0]
        assert page.act_button.getZ(base.aspect2d) == pytest.approx(
            done.getZ(base.aspect2d)
        )
        assert page.end_combat_button.getZ(base.aspect2d) == pytest.approx(
            done.getZ(base.aspect2d)
        )
        debug_bottom = (
            page.debug_frame.getZ(base.aspect2d) + page.debug_frame["frameSize"][2]
        )
        assert page.act_button.getZ(base.aspect2d) + page.act_button["frameSize"][3] < debug_bottom
        assert page.debug_label is not None
        assert "Turn order:" in page.debug_label["text"]
        assert "Active turn:" in page.debug_label["text"]
        assert any("Round 1 begins (10 seconds)." in line for line in ui.debug_messages)
        base.graphicsEngine.renderFrame()
        assert _debug_text_bottom(base, page.debug_label) == pytest.approx(
            debug_bottom + DEBUG_SNAP_PAD, abs=0.01
        )

        first_id = page._combat.active_combatant_id
        first_name = next(
            combatant.name for combatant in page._combat.combatants
            if combatant.id == first_id
        )
        assert first_name in page.member_label["text"]
        page.act_button["command"]()
        assert page._combat.active_combatant_id != first_id
        next_name = next(
            combatant.name for combatant in page._combat.combatants
            if combatant.id == page._combat.active_combatant_id
        )
        assert next_name in page.member_label["text"]
        assert any("completes their turn." in line for line in ui.debug_messages)
        party_bottom = page.party_frame["frameSize"][2]
        debug_top = page.debug_frame["frameSize"][3]
        assert party_bottom - debug_top == pytest.approx(
            2 * base.getAspectRatio() * 0.01
        )
        for index in range(16):
            ui.debug_log(f"combat overflow {index} keeps wrapping across the panel")
        base.graphicsEngine.renderFrame()
        assert _debug_text_bottom(base, page.debug_label) == pytest.approx(
            debug_bottom + DEBUG_SNAP_PAD, abs=0.01
        )

        received = []
        listener.accept("combat_done", lambda: received.append(True))
        page.end_combat_button["command"]()
        assert received == [True]
    finally:
        listener.ignoreAll()
        if page is not None:
            page.destroy()
        base.destroy()


def test_combat_hides_test_buttons_when_testing_is_disabled(tmp_path):
    textures = ensure_textures(tmp_path)
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    try:
        page = CombatPage(base, gui.GuiRoot(base), make_client((2, 1)),
                          texture_paths=textures)
        page.display()
        assert page.debug_frame.isHidden()
        assert page.act_button.isHidden()
        assert page.end_combat_button.isHidden()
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
        tile_edges = (.004, 1 / 3, 2 / 3, .996)
        tile_mids = (1 / 6, .5, 5 / 6)
        line_points = ([(u, v) for u in tile_edges for v in tile_mids]
                       + [(u, v) for v in tile_edges for u in tile_mids])
        interior_points = [(u, v) for u in tile_mids for v in tile_mids]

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


@pytest.mark.parametrize("position", [(2, 1), (2, 4), (3, 6)])
def test_combat_fades_only_walls_that_cover_combatants(tmp_path, position):
    textures = ensure_textures(tmp_path)
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    try:
        page = CombatPage(
            base, gui.GuiRoot(base), make_client(position),
            texture_paths=textures,
        )
        page.display()
        walls = [
            node for node in page._room.getChildren()
            if node.getName().startswith("boundary-")
        ]
        tokens = list(page._party_tokens) + [page._opponent_token]
        unit_bounds = [
            token.getTightBounds(base.render) for token in tokens
        ]
        faded = []
        opaque = []
        for wall in walls:
            covers_unit = any(
                page._wall_occludes_unit(wall, bounds) for bounds in unit_bounds
            )
            if covers_unit:
                faded.append(wall)
                assert wall in page._cutaway_walls
                assert wall.hasTransparency()
                assert wall.getColorScale()[3] == pytest.approx(CUTAWAY_ALPHA, abs=1e-3)
                assert wall.getBinName() == "transparent"
            else:
                opaque.append(wall)
                assert wall not in page._cutaway_walls
                assert not wall.hasTransparency()
                assert wall.getColorScale()[3] == pytest.approx(1.0)
                wall_lower, wall_upper = wall.getTightBounds(base.render)
                assert wall_upper.z == pytest.approx(COMBAT_WALL_HEIGHT, abs=1e-4)
        assert opaque
        assert len(faded) < len(walls) / 2
        for token in tokens:
            assert token.getBinName() == "fixed"
        page.handle_act()
        assert {wall.getName() for wall in page._cutaway_walls} == {
            wall.getName() for wall in faded
        }
    finally:
        if page is not None:
            page.destroy()
        base.destroy()


def test_combat_fades_west_and_south_walls_that_hide_a_hallway_unit(tmp_path):
    textures = ensure_textures(tmp_path)
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    try:
        page = CombatPage(
            base, gui.GuiRoot(base), make_client((2, 4)),
            texture_paths=textures,
        )
        page.display()
        square = (3, 0)
        anchor = page._room.find("**/combat-opponent-test-guard-anchor")
        center_x, center_y = page._tactical_square_center(square)
        anchor.setPos(center_x, center_y, anchor.getZ())
        page._update_wall_occlusion()
        faded_names = {wall.getName() for wall in page._cutaway_walls}
        assert "boundary-1-west" in faded_names
        assert "boundary-1-south" in faded_names
        east_wall = page._room.find("**/boundary-1-east")
        assert not east_wall.isEmpty()
        assert east_wall.getName() not in faded_names
        assert not east_wall.hasTransparency()
        west_wall = page._room.find("**/boundary-1-west")
        assert west_wall.hasTransparency()
        assert west_wall.getColorScale()[3] == pytest.approx(CUTAWAY_ALPHA, abs=1e-3)
        assert page._opponent_token.getBinName() == "fixed"
    finally:
        if page is not None:
            page.destroy()
        base.destroy()


def test_combat_member_panel_follows_the_active_initiative_turn(tmp_path):
    textures = ensure_textures(tmp_path)
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    try:
        page = CombatPage(
            base, gui.GuiRoot(base), make_client((2, 1)),
            texture_paths=textures,
        )
        page.display()
        seen = []
        for _ in page._combat.turn_order:
            active = next(
                combatant for combatant in page._combat.combatants
                if combatant.id == page._combat.active_combatant_id
            )
            assert active.name in page.member_label["text"]
            assert "AC" in page.member_label["text"]
            assert "HP" in page.member_label["text"]
            seen.append(active.name)
            page.handle_act()
        assert set(seen) == {combatant.name for combatant in page._combat.combatants}
        assert len(page.buttons._items) == 1
    finally:
        if page is not None:
            page.destroy()
            page.destroy()
        base.destroy()