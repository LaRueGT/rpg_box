"""Presentation-only tactical view for the combat test encounter."""

import math
from itertools import count
from pathlib import Path

from direct.showbase.DirectObject import DirectObject
from direct.showbase.MessengerGlobal import messenger
from direct.task import Task
from panda3d.core import (
    CardMaker,
    Filename,
    LineSegs,
    Mat4,
    OrthographicLens,
    Point2,
    Point3,
    TextureStage,
    TransparencyAttrib,
)

from protocol.views import DIRECTION_OFFSETS
from ui.gui import ACTION_BUTTON_FRAME, action_bar_pos, action_button_top, screen_margin, snap_debug_panel
from ui.layout import LayoutLoader, ui_layout_values
from ui.pages.exploration_page import RoomViewportMixin, SQUARES_PER_CELL, TILE_SIZE
from ui.pages.matte_menu_page import MatteMenu


GRID_SIZE = TILE_SIZE / SQUARES_PER_CELL
CAMERA_PITCH = -90
CAMERA_VISIBLE_TILES = 12
GRID_SPAN = CAMERA_VISIBLE_TILES * GRID_SIZE
CAMERA_DISTANCE = GRID_SPAN
CAMERA_HEADING = 0
CAMERA_ROLL = 0
CAMERA_NEAR = -100
CAMERA_FAR = 200
CAMERA_PAN_STEP = GRID_SIZE
CAMERA_PAN_RANGE = GRID_SPAN / 2
CAMERA_ZOOM_STEP = 1.1
CAMERA_FILM_SPAN_MIN = GRID_SPAN / 4
CAMERA_FILM_SPAN_MAX = GRID_SPAN * 2
CAMERA_COVERAGE_TOLERANCE = .02
CAMERA_FRAME_MARGIN = .97
SHEAR_X = 0.85
SHEAR_Y = 0.95
COMBAT_WALL_HEIGHT = 1.0 * GRID_SIZE
COMBAT_WALL_THICKNESS = 1.0
SPRITE_SCALE = 1.5 * GRID_SIZE / 5
WALL_FACE_TOP = (1.0, 0.97, 0.90, 1)
WALL_FACE_FRONT = (0.70, 0.68, 0.64, 1)
WALL_FACE_SIDE = (0.42, 0.40, 0.38, 1)
WALL_FACE_BACK = (0.60, 0.58, 0.54, 1)
WALL_FACE_RIGHT = (0.50, 0.48, 0.45, 1)
WALL_FACE_BOTTOM = (0.32, 0.30, 0.28, 1)
SPRITE_PITCH = -60
SPRITE_HEIGHT_SCALE = 1.2
TOKEN_Z = 0.02
TURN_BOX_Z = 0.04
TURN_BOX_COLOR = (.95, .78, .22, 1)
CUTAWAY_ALPHA = 0.30
WALL_OCCLUSION_PAD = 0.25
TOKEN_BIN_ORDER = 10
CUTAWAY_WALL_BIN_ORDER = 20
PLAYER_MODELS = frozenset(("fighter", "thief", "wizard", "cleric"))
MODEL_DIR = Path(__file__).resolve().parents[3] / "assets" / "models"
LAYOUT_TASK_IDS = count()


def tactical_square_cell(square):
    """Return the one-based map cell containing a zero-based tactical square."""
    x, y = square
    return x // SQUARES_PER_CELL + 1, y // SQUARES_PER_CELL + 1


def _cell_position(cell):
    position = getattr(cell, "position", None)
    return position if position is not None else (cell.x, cell.y)


class CombatPage(DirectObject, RoomViewportMixin):
    """Show a tactical viewport alongside combat text and contextual actions."""

    VIEWPORT_LAYOUT = "combat.xml"
    FLOOR_GRID_ENABLED = True
    FLOOR_GRID_SCALE = float(SQUARES_PER_CELL)
    GOLDEN_SPLIT = (math.sqrt(5) - 1) / 2

    def __init__(self, base, ui, client, scene=None, texture_paths=None):
        DirectObject.__init__(self)
        self.base_window, self.ui, self.client = base, ui, client
        combat = client.combat_view()
        if combat is None or combat.map is None:
            raise RuntimeError("The server did not provide a combat view.")
        self._destroyed = False
        self._button_revision = 0
        self._button_instances = []
        self._layout_aspect = None
        self._framing_aspect = None
        self._camera_target = (0.0, 0.0)
        self._camera_film_span = GRID_SPAN
        self._combat = combat
        self._combat_map = combat.map
        self._position = combat.position
        self._party = combat.party
        self._party_spawn_squares = combat.party_squares
        self._opponent_square = combat.opponent_square
        self._layout_task_name = f"combat-layout-{next(LAYOUT_TASK_IDS)}"
        values = ui_layout_values(ui)
        values.update({"base_window": base, **self._layout_values(base.getAspectRatio())})
        self.layout_loader = LayoutLoader(self, ui, values=values)
        self.widgets = self.layout_loader.load("combat_page.xml")
        self.viewport_frame = self.widgets["viewport_frame"]
        self.party_frame = self.widgets["party_frame"]
        self.combat_title = self.widgets["combat_title"]
        self.member_label = self.widgets["member_label"]
        self.debug_frame = self.widgets["debug_frame"]
        self.act_button = self.widgets["act_button"]
        self.end_combat_button = self.widgets["end_combat_button"]
        self.buttons = self.widgets["buttons"]
        self.debug_label = None
        self._debug_instance = None
        self._debug_revision = 0
        self._logged_combat_lines = 0
        self._turn_box = None
        self._combatant_tokens = {}
        self.act_button["command"] = self.handle_act
        self.end_combat_button["command"] = self.handle_end_combat
        if not self._testing_enabled():
            self.debug_frame.hide()
            self.act_button.hide()
            self.end_combat_button.hide()
        elif hasattr(self.ui, "add_debug_listener"):
            self.ui.add_debug_listener(self._append_debug_message)
        self._cutaway_walls = []
        self._combat_walls = []
        self._init_room_viewport(base, ui, texture_paths, self.viewport_frame,
                                 self.VIEWPORT_LAYOUT, combat.map)
        self._background_floor = self._build_background_floor(self._position)
        self._party_tokens = []
        self._opponent_token = None
        self._build_tokens()
        self._index_combatant_tokens()
        self._configure_camera()
        self._sync_layout(base.getAspectRatio())
        self._bind_inputs()
        self.base_window.taskMgr.add(self._layout_update, self._layout_task_name)

    @classmethod
    def _layout_values(cls, aspect):
        margin = screen_margin(aspect)
        panel_top = 1.0 - margin
        panel_bottom = action_button_top(aspect) + margin
        screen_left = -aspect + margin
        screen_right = aspect - margin
        available_width = max(.5, screen_right - screen_left - margin)
        viewport_width = available_width * cls.GOLDEN_SPLIT
        text_width = available_width - viewport_width
        content_left = .07
        content_right = max(content_left + .1, text_width - .07)
        story_width = max(10, int((content_right - content_left) * 19.5))
        exploration = MatteMenu.layout_for_aspect(aspect)
        party_left, party_right, _party_bottom, party_top = exploration["party_bounds"]
        debug_left, debug_right, debug_bottom, debug_top = exploration["debug_bounds"]
        debug_pad = min(0.06, (party_right - party_left) * 0.08)
        action_z = action_bar_pos(aspect)[2]
        end_half_width = 0.28
        act_half_width = (ACTION_BUTTON_FRAME[1] - ACTION_BUTTON_FRAME[0]) / 2
        end_combat_x = screen_right - end_half_width
        act_x = end_combat_x - end_half_width - margin - act_half_width
        return {
            "viewport_bounds": (0, viewport_width, panel_bottom, panel_top),
            "viewport_pos": (screen_left, 0, 0),
            "party_bounds": (party_left, party_right, panel_bottom, party_top),
            "testing_party_bounds": (
                party_left, party_right, debug_top + margin, party_top,
            ),
            "title_pos": (party_left + .07, 0, party_top - 0.08),
            "member_pos": (party_left + .07, 0, party_top - 0.22),
            "member_wordwrap": story_width,
            "debug_bounds": (debug_left, debug_right, debug_bottom, debug_top),
            "debug_canvas_size": (
                debug_left + debug_pad, debug_right - debug_pad, -0.50, 0.36,
            ),
            "debug_width": max(12, int((debug_right - debug_left - 2 * debug_pad) * 22)),
            "act_pos": (act_x, 0, action_z),
            "end_combat_pos": (end_combat_x, 0, action_z),
        }

    def _bind_inputs(self):
        self.accept("escape", self.handle_back)
        self.accept("arrow_left", self._pan_camera_focus, [-CAMERA_PAN_STEP, 0])
        self.accept("arrow_right", self._pan_camera_focus, [CAMERA_PAN_STEP, 0])
        self.accept("arrow_up", self._pan_camera_focus, [0, CAMERA_PAN_STEP])
        self.accept("arrow_down", self._pan_camera_focus, [0, -CAMERA_PAN_STEP])
        self.accept("wheel_up", self._zoom_camera_film, [1 / CAMERA_ZOOM_STEP])
        self.accept("wheel_down", self._zoom_camera_film, [CAMERA_ZOOM_STEP])

    def _layout_update(self, task):
        self._sync_layout()
        return Task.cont

    def _sync_layout(self, aspect=None):
        if self._destroyed:
            return
        aspect = float(self.base_window.getAspectRatio() if aspect is None else aspect)
        if self._layout_aspect is not None and math.isclose(aspect, self._layout_aspect):
            return
        values = self._layout_values(aspect)
        self.viewport_frame["frameSize"] = values["viewport_bounds"]
        self.viewport_frame.setPos(*values["viewport_pos"])
        self.party_bounds = (
            values["testing_party_bounds"]
            if self._testing_enabled()
            else values["party_bounds"]
        )
        self.party_frame["frameSize"] = self.party_bounds
        self.combat_title.setPos(*values["title_pos"])
        self.member_label.setPos(*values["member_pos"])
        self.member_label["text_wordwrap"] = values["member_wordwrap"]
        self.debug_bounds = values["debug_bounds"]
        self.debug_frame["frameSize"] = self.debug_bounds
        self.act_button.setPos(*values["act_pos"])
        self.end_combat_button.setPos(*values["end_combat_pos"])
        self.debug_width = values["debug_width"]
        self.buttons.update_aspect(aspect)
        self._layout_aspect = aspect
        if self.viewport_widget is not None:
            self.viewport_widget.sync_viewport()
            self._sync_camera_film()
        if self._testing_enabled():
            self._refresh_debug_panel()

    def _sync_camera_film(self):
        if self._camera is None:
            return
        lens = self._ensure_orthographic_lens()
        aspect = lens.getAspectRatio()
        film_span = self._camera_film_span
        if aspect >= 1:
            film_width = film_span
            film_height = film_span / aspect
        else:
            film_height = film_span
            film_width = film_span * aspect
        lens.setFilmSize(film_width, film_height)
        lens.setNearFar(CAMERA_NEAR, CAMERA_FAR)
        self._apply_oblique_projection()
        if self._framing_aspect is None or not math.isclose(
                aspect, self._framing_aspect, rel_tol=1e-4, abs_tol=1e-4):
            self._sync_camera_framing(aspect)

    def _ensure_orthographic_lens(self):
        lens = self._camera.node().getLens()
        if isinstance(lens, OrthographicLens):
            return lens
        ortho = OrthographicLens()
        ortho.setAspectRatio(lens.getAspectRatio())
        ortho.setNearFar(CAMERA_NEAR, CAMERA_FAR)
        self._camera.node().setLens(ortho)
        return ortho

    @staticmethod
    def _cabinet_shear_mat():
        return Mat4(
            1, 0, 0, 0,
            0, 1, 0, 0,
            SHEAR_X, SHEAR_Y, 1, 0,
            0, 0, 0, 1,
        )

    @staticmethod
    def _inverse_shear_mat():
        inverse = Mat4(CombatPage._cabinet_shear_mat())
        inverse.invertInPlace()
        return inverse

    def _apply_oblique_projection(self):
        if self._camera is None:
            return
        lens = self._camera.node().getLens()
        inverse = Mat4(self._cabinet_shear_mat())
        inverse.invertInPlace()
        lens.setViewMat(
            self._camera.getMat(self.base_window.render)
            * inverse
            * self.base_window.render.getMat(self._camera)
        )

    @staticmethod
    def _camera_position_for_target(target):
        x, y = target
        return (x, y, CAMERA_DISTANCE)

    def _set_camera_target(self, target):
        self._camera_target = (float(target[0]), float(target[1]))
        self._camera.setPos(*self._camera_position_for_target(self._camera_target))
        self._camera.setHpr(CAMERA_HEADING, CAMERA_PITCH, CAMERA_ROLL)
        self._apply_oblique_projection()
        self._shadow_light.setPos(self._camera.getX() - 15, self._camera.getY() - 20, 35)
        self._shadow_light.lookAt(self._camera.getX(), self._camera.getY(), 0)

    def _pan_camera_focus(self, dx, dy):
        target = (self._camera_target[0] + dx, self._camera_target[1] + dy)
        self._set_camera_target(target)

    def _zoom_camera_film(self, factor):
        self._camera_film_span = min(
            CAMERA_FILM_SPAN_MAX,
            max(CAMERA_FILM_SPAN_MIN, self._camera_film_span * factor),
        )
        self._sync_camera_film()

    def _project_to_film(self, point):
        camera_point = self._camera.getRelativePoint(self.base_window.render, point)
        projected = Point2()
        if not self._camera.node().getLens().project(camera_point, projected):
            return None
        return projected.x, projected.y, camera_point.y

    @staticmethod
    def _clip_polygon(polygon, axis, boundary, keep_greater):
        if not polygon:
            return []
        clipped = []
        previous = polygon[-1]
        previous_value = previous[axis]
        previous_inside = previous_value >= boundary if keep_greater else previous_value <= boundary
        for current in polygon:
            current_value = current[axis]
            current_inside = current_value >= boundary if keep_greater else current_value <= boundary
            if current_inside != previous_inside:
                amount = (boundary - previous_value) / (current_value - previous_value)
                clipped.append(tuple(
                    previous[index] + amount * (current[index] - previous[index])
                    for index in range(len(previous))
                ))
            if current_inside:
                clipped.append(current)
            previous, previous_value, previous_inside = current, current_value, current_inside
        return clipped

    def _projected_cell_area(self, cell):
        center_x, center_y = self._cell_center(_cell_position(cell))
        half_tile = TILE_SIZE / 2
        polygon = [
            Point3(center_x + x_offset, center_y + y_offset, 0)
            for x_offset, y_offset in ((-half_tile, -half_tile),
                                       (half_tile, -half_tile),
                                       (half_tile, half_tile),
                                       (-half_tile, half_tile))
        ]
        camera_polygon = [
            tuple(self._camera.getRelativePoint(self.base_window.render, point))
            for point in polygon
        ]
        near = self._camera.node().getLens().getNear() + 1e-4
        camera_polygon = self._clip_polygon(camera_polygon, 1, near, True)
        if len(camera_polygon) < 3:
            return 0
        projected = []
        lens = self._camera.node().getLens()
        for point in camera_polygon:
            film_point = Point2()
            if not lens.project(Point3(*point), film_point):
                continue
            projected.append((film_point.x, film_point.y))
        for axis, boundary, keep_greater in (
                (0, -1, True), (0, 1, False), (1, -1, True), (1, 1, False)):
            projected = self._clip_polygon(projected, axis, boundary, keep_greater)
        if len(projected) < 3:
            return 0
        return abs(sum(
            point[0] * projected[(index + 1) % len(projected)][1]
            - projected[(index + 1) % len(projected)][0] * point[1]
            for index, point in enumerate(projected)
        )) / 2

    def _visible_map_area(self, cells=None):
        cells = self._combat_map.cells if cells is None else cells
        return sum(self._projected_cell_area(cell) for cell in cells) / 4

    def _camera_target_is_framed(self, target):
        self._set_camera_target(target)
        center_x, center_y = self._cell_center(self._position)
        half_tile = TILE_SIZE / 2
        active_cell = [
            Point3(center_x + x_offset, center_y + y_offset, 0)
            for x_offset, y_offset in ((-half_tile, -half_tile),
                                       (half_tile, -half_tile),
                                       (half_tile, half_tile),
                                       (-half_tile, half_tile))
        ]
        bounds = active_cell
        for token in self._party_tokens:
            token_bounds = token.getTightBounds(self.base_window.render)
            if token_bounds is None:
                continue
            lower, upper = token_bounds
            bounds.extend(
                Point3(x, y, z)
                for x in (lower.x, upper.x)
                for y in (lower.y, upper.y)
                for z in (lower.z, upper.z)
            )
        for point in bounds:
            projected = self._project_to_film(point)
            if projected is None:
                return False
            x, y, depth = projected
            if depth <= self._camera.node().getLens().getNear():
                return False
            if not (-CAMERA_FRAME_MARGIN <= x <= CAMERA_FRAME_MARGIN
                    and -CAMERA_FRAME_MARGIN <= y <= CAMERA_FRAME_MARGIN):
                return False
        return True

    def _choose_camera_target(self):
        origin = self._cell_center(self._position)
        candidates = {origin}
        steps = int(CAMERA_PAN_RANGE / CAMERA_PAN_STEP)
        for x_step in range(-steps, steps + 1):
            for y_step in range(-steps, steps + 1):
                candidates.add((origin[0] + x_step * CAMERA_PAN_STEP,
                                origin[1] + y_step * CAMERA_PAN_STEP))
        for cell in self._combat_map.cells:
            center = self._cell_center(_cell_position(cell))
            if math.dist(center, origin) <= CAMERA_PAN_RANGE:
                candidates.add(center)

        framed = []
        for target in candidates:
            if not self._camera_target_is_framed(target):
                continue
            framed.append((self._visible_map_area(), math.dist(target, origin), target))
        if not framed:
            return origin
        best_coverage = max(coverage for coverage, _, _ in framed)
        comparable = [item for item in framed
                      if item[0] >= best_coverage - CAMERA_COVERAGE_TOLERANCE]
        return min(comparable, key=lambda item: (item[1], -item[0]))[2]

    def _sync_camera_framing(self, aspect):
        if not self._center_camera_on_active_turn():
            self._set_camera_target(self._choose_camera_target())
        self._framing_aspect = aspect

    def _build_background_floor(self, position):
        size = self.viewport_widget.far * 4
        half_size = size / 2
        center_x, center_y = self._cell_center(position)
        return self._make_surface(
            "combat-background-floor",
            (-half_size, half_size, -half_size, half_size),
            (center_x, center_y, -.05), self._floor_textures[0], pitch=-90,
            texture_scale=(size / TILE_SIZE, size / TILE_SIZE), floor_grid=0.0,
        )

    def _configure_camera(self):
        self._ensure_orthographic_lens()
        if not self._center_camera_on_active_turn():
            self._set_camera_target(self._cell_center(self._position))
        self._sync_camera_film()

    def _build_room(self):
        super()._build_room()
        self._replace_boundary_cards_with_boxes()

    def _replace_boundary_cards_with_boxes(self):
        for wall in list(self._room.getChildren()):
            if wall.getName().startswith("boundary-"):
                wall.removeNode()
        self._combat_walls = []
        half_tile = TILE_SIZE / 2
        occupied = {(cell.x, cell.y) for cell in self._world_map.cells}
        for cell in self._world_map.cells:
            center_x = (cell.x - 1) * TILE_SIZE - half_tile
            center_y = (cell.y - 1) * TILE_SIZE - half_tile
            for direction, (dx, dy) in DIRECTION_OFFSETS.items():
                kind = cell.boundaries[direction]
                if (cell.x + dx, cell.y + dy) in occupied:
                    if kind != "wall" or direction not in ("north", "east"):
                        continue
                elif kind == "open":
                    continue
                if direction == "north":
                    position = (center_x, center_y + half_tile, 0)
                    size = (TILE_SIZE, COMBAT_WALL_THICKNESS, COMBAT_WALL_HEIGHT)
                elif direction == "south":
                    position = (center_x, center_y - half_tile, 0)
                    size = (TILE_SIZE, COMBAT_WALL_THICKNESS, COMBAT_WALL_HEIGHT)
                elif direction == "east":
                    position = (center_x + half_tile, center_y, 0)
                    size = (COMBAT_WALL_THICKNESS, TILE_SIZE, COMBAT_WALL_HEIGHT)
                else:
                    position = (center_x - half_tile, center_y, 0)
                    size = (COMBAT_WALL_THICKNESS, TILE_SIZE, COMBAT_WALL_HEIGHT)
                is_doorway = kind == "doorway"
                texture = (
                    self._exit_texture
                    if is_doorway
                    else self._wall_textures[cell.id % len(self._wall_textures)]
                )
                self._combat_walls.append(self._make_wall_box(
                    f"boundary-{cell.id}-{direction}",
                    position,
                    size,
                    texture,
                    texture_scale=(0.5, 1) if is_doorway else (1, 1),
                ))

    def _make_wall_box(self, name, position, size, texture, texture_scale=(1, 1)):
        length_x, length_y, height = size
        half_x, half_y = length_x / 2, length_y / 2
        wall = self._room.attachNewNode(name)
        wall.setPos(*position)
        wall.setShaderInput("floor_grid", 0.0)
        faces = (
            ("top", (-half_x, half_x, -half_y, half_y), (0, 0, height), (0, -90, 0), WALL_FACE_TOP),
            ("bottom", (-half_x, half_x, -half_y, half_y), (0, 0, 0), (0, 90, 0), WALL_FACE_BOTTOM),
            ("front", (-half_x, half_x, 0, height), (0, -half_y, 0), (0, 0, 0), WALL_FACE_FRONT),
            ("back", (-half_x, half_x, 0, height), (0, half_y, 0), (180, 0, 0), WALL_FACE_BACK),
            ("left", (-half_y, half_y, 0, height), (-half_x, 0, 0), (-90, 0, 0), WALL_FACE_SIDE),
            ("right", (-half_y, half_y, 0, height), (half_x, 0, 0), (90, 0, 0), WALL_FACE_RIGHT),
        )
        for face_name, frame, face_pos, hpr, color in faces:
            card = CardMaker(f"{name}-{face_name}")
            card.setFrame(*frame)
            face = wall.attachNewNode(card.generate())
            face.setPos(*face_pos)
            face.setHpr(*hpr)
            face.setTexture(texture, 1)
            face.setTexScale(TextureStage.getDefault(), *texture_scale)
            face.setColor(*color)
            face.setLightOff(1)
            face.setShaderOff(1)
            face.setTwoSided(True)
        return wall

    @staticmethod
    def _axis_shear_overlap(wall_min, wall_max, unit_min, unit_max, shear, height):
        if abs(shear) < 1e-8:
            if wall_max < unit_min or wall_min > unit_max:
                return None
            return 0.0, height
        if shear > 0:
            z_lo = (unit_min - wall_max) / shear
            z_hi = (unit_max - wall_min) / shear
        else:
            z_lo = (unit_max - wall_min) / shear
            z_hi = (unit_min - wall_max) / shear
        z_lo = max(z_lo, 0.0)
        z_hi = min(z_hi, height)
        if z_lo > z_hi:
            return None
        return z_lo, z_hi

    def _wall_occludes_unit(self, wall, unit_bounds):
        wall_lower, wall_upper = wall.getTightBounds(self.base_window.render)
        if wall_lower is None:
            return False
        unit_lower, unit_upper = unit_bounds
        height = max(wall_upper.z - wall_lower.z, COMBAT_WALL_HEIGHT)
        pad = WALL_OCCLUSION_PAD
        x_range = self._axis_shear_overlap(
            wall_lower.x, wall_upper.x,
            unit_lower.x - pad, unit_upper.x + pad,
            SHEAR_X, height,
        )
        y_range = self._axis_shear_overlap(
            wall_lower.y, wall_upper.y,
            unit_lower.y - pad, unit_upper.y + pad,
            SHEAR_Y, height,
        )
        if x_range is None or y_range is None:
            return False
        return max(x_range[0], y_range[0]) <= min(x_range[1], y_range[1])

    @staticmethod
    def _set_wall_cutaway(wall, faded):
        if faded:
            wall.setTransparency(TransparencyAttrib.MAlpha)
            wall.setAlphaScale(CUTAWAY_ALPHA)
            wall.setDepthWrite(False)
            wall.setBin("transparent", CUTAWAY_WALL_BIN_ORDER)
            return
        wall.clearTransparency()
        wall.setAlphaScale(1.0)
        wall.setDepthWrite(True)
        wall.clearBin()

    def _occlusion_tokens(self):
        tokens = [
            token for token in self._party_tokens
            if token is not None and not token.isEmpty()
        ]
        if self._opponent_token is not None and not self._opponent_token.isEmpty():
            tokens.append(self._opponent_token)
        return tokens

    def _update_wall_occlusion(self):
        # Cabinet shear extrudes wall tops toward +X/+Y, so west and south walls
        # can cover units standing to their east or north.
        if self._room is None or self._room.isEmpty():
            self._cutaway_walls = []
            return
        unit_bounds = []
        for token in self._occlusion_tokens():
            lower, upper = token.getTightBounds(self.base_window.render)
            if lower is not None:
                unit_bounds.append((lower, upper))
        faded = []
        for wall in self._combat_walls:
            if wall is None or wall.isEmpty():
                continue
            occludes = any(
                self._wall_occludes_unit(wall, bounds) for bounds in unit_bounds
            )
            self._set_wall_cutaway(wall, occludes)
            if occludes:
                faded.append(wall)
        self._cutaway_walls = faded

    @staticmethod
    def _cell_center(position):
        x, y = position
        return ((x - 1) * TILE_SIZE - TILE_SIZE / 2,
                (y - 1) * TILE_SIZE - TILE_SIZE / 2)

    def _tactical_square_center(self, square):
        cell_position = tactical_square_cell(square)
        center_x, center_y = self._cell_center(cell_position)
        offset = (SQUARES_PER_CELL - 1) / 2
        return (
            center_x + (square[0] % SQUARES_PER_CELL - offset) * GRID_SIZE,
            center_y + (square[1] % SQUARES_PER_CELL - offset) * GRID_SIZE,
        )

    @staticmethod
    def _heading_toward(source, target):
        dx = target[0] - source[0]
        dy = target[1] - source[1]
        return math.degrees(math.atan2(dx, -dy))

    def _build_tokens(self):
        # These sample figures illustrate the test view; they are not rules-owned combatants.
        members = self._party or (None,)
        for index, member in enumerate(members):
            name = getattr(member, "name", None) or "Party"
            model_name = getattr(member, "model", "fighter")
            if model_name not in PLAYER_MODELS:
                model_name = "fighter"
            path = MODEL_DIR / f"{model_name}.egg"
            token = self.base_window.loader.loadModel(str(Filename.fromOsSpecific(str(path))))
            if token is None or token.isEmpty():
                raise RuntimeError(f"Unable to load model: {path}")
            square = self._party_spawn_squares[index]
            token = self._place_combat_model(
                token,
                f"combat-party-{index + 1}",
                square,
                self._heading_toward(square, self._opponent_square),
            )
            token.setTag("model", model_name)
            token.setTag("combatant", name)
            self._party_tokens.append(token)

        path = MODEL_DIR / "goblin_guard.egg"
        self._opponent_token = self.base_window.loader.loadModel(
            str(Filename.fromOsSpecific(str(path)))
        )
        if self._opponent_token is None or self._opponent_token.isEmpty():
            raise RuntimeError(f"Unable to load model: {path}")
        self._opponent_token = self._place_combat_model(
            self._opponent_token,
            "combat-opponent-test-guard",
            self._opponent_square,
            0,
        )
        self._opponent_token.setTwoSided(True)
        self._opponent_token.setTag("model", "goblin_guard")
        self._opponent_token.setTag("combatant", "Test Guard")
        self._update_wall_occlusion()

    def _place_combat_model(self, token, name, square, heading):
        center_x, center_y = self._tactical_square_center(square)
        anchor = self._room.attachNewNode(f"{name}-anchor")
        anchor.setPos(center_x, center_y, TOKEN_Z)
        shear = anchor.attachNewNode(f"{name}-unshear")
        shear.setMat(self._inverse_shear_mat())
        tilt = shear.attachNewNode(f"{name}-tilt")
        tilt.setP(SPRITE_PITCH)
        token.reparentTo(tilt)
        token.setName(name)
        token.setH(heading)
        self._orient_combat_model(token)
        token.setLightOff(1)
        token.setShaderOff(1)
        token.setBin("fixed", TOKEN_BIN_ORDER)
        lower, _upper = token.getTightBounds(self._room)
        if lower is not None and lower.z < TOKEN_Z:
            anchor.setZ(anchor.getZ() + TOKEN_Z - lower.z)
        return token

    @staticmethod
    def _orient_combat_model(token):
        token.setScale(SPRITE_SCALE, SPRITE_SCALE, SPRITE_SCALE * SPRITE_HEIGHT_SCALE)
        token.setP(0)
        token.setR(0)

    def _testing_enabled(self):
        return bool(getattr(self.ui, "test_mode", False))

    def _index_combatant_tokens(self):
        self._combatant_tokens = {}
        party_combatants = [
            combatant for combatant in getattr(self._combat, "combatants", ())
            if combatant.side == "character"
        ]
        for token, combatant in zip(self._party_tokens, party_combatants):
            token.setTag("combatant_id", combatant.id)
            self._combatant_tokens[combatant.id] = token
        npc = next(
            (combatant for combatant in getattr(self._combat, "combatants", ())
             if combatant.side == "npc"),
            None,
        )
        if npc is not None and self._opponent_token is not None:
            self._opponent_token.setTag("combatant_id", npc.id)
            self._combatant_tokens[npc.id] = self._opponent_token

    def _active_token(self):
        combatant_id = getattr(self._combat, "active_combatant_id", None)
        return self._combatant_tokens.get(combatant_id)

    def _center_camera_on_active_turn(self):
        token = self._active_token()
        if token is None or token.isEmpty():
            return False
        position = token.getPos(self.base_window.render)
        self._set_camera_target((position.x, position.y))
        return True

    def _clear_turn_box(self):
        if self._turn_box is not None and not self._turn_box.isEmpty():
            self._turn_box.removeNode()
        self._turn_box = None

    def _active_square(self):
        combatant_id = getattr(self._combat, "active_combatant_id", None)
        for combatant in getattr(self._combat, "combatants", ()) or ():
            if combatant.id == combatant_id:
                return combatant.square
        return None

    def _draw_turn_box(self, token):
        self._clear_turn_box()
        square = self._active_square()
        if square is not None:
            center_x, center_y = self._tactical_square_center(square)
        else:
            position = token.getPos(self.base_window.render)
            center_x, center_y = position.x, position.y
        half = GRID_SIZE / 2
        lines = LineSegs("combat-turn-box")
        lines.setThickness(2.5)
        lines.setColor(*TURN_BOX_COLOR)
        corners = (
            (center_x - half, center_y - half, TURN_BOX_Z),
            (center_x + half, center_y - half, TURN_BOX_Z),
            (center_x + half, center_y + half, TURN_BOX_Z),
            (center_x - half, center_y + half, TURN_BOX_Z),
        )
        lines.moveTo(*corners[0])
        for corner in corners[1:] + corners[:1]:
            lines.drawTo(*corner)
        box = self._room.attachNewNode(lines.create())
        box.setLightOff(1)
        box.setShaderOff(1)
        self._turn_box = box

    def _present_turn(self):
        token = self._active_token()
        if token is None:
            self._clear_turn_box()
            self._refresh_member_details()
            self._update_wall_occlusion()
            return
        self._center_camera_on_active_turn()
        self._draw_turn_box(token)
        self._refresh_member_details()
        self._update_wall_occlusion()

    def _print_new_combat_log(self):
        log = tuple(getattr(self._combat, "log", ()) or ())
        for line in log[self._logged_combat_lines:]:
            if hasattr(self.ui, "debug_log"):
                self.ui.debug_log(line)
        self._logged_combat_lines = len(log)
        if self._testing_enabled():
            self._refresh_debug_panel()

    def _debug_buffer_text(self):
        if not self._testing_enabled():
            return ""
        return "\n".join(getattr(self.ui, "debug_messages", ()))

    def _append_debug_message(self, _message):
        if self._destroyed:
            return
        self._refresh_debug_panel()

    def _refresh_debug_panel(self):
        if self._destroyed or not self._testing_enabled() or self.debug_frame is None:
            return
        if self.debug_frame.isEmpty():
            return
        text = self._debug_buffer_text()
        if self.debug_label is not None:
            self.debug_label.destroy()
            if self._debug_instance:
                self.layout_loader.forget_instance(self._debug_instance)
            self.debug_label = None
        debug_width = getattr(self, "debug_width", 24)
        debug_bounds = getattr(self, "debug_bounds", (0, 1, 0, 1))
        pad = min(0.06, (debug_bounds[1] - debug_bounds[0]) * 0.08)
        canvas_left = debug_bounds[0] + pad
        canvas_right = max(canvas_left + 0.2, debug_bounds[1] - pad)
        self.debug_frame["canvasSize"] = (
            canvas_left, canvas_right, -0.50, 0.36,
        )
        self._debug_revision += 1
        self._debug_instance = f"combat_debug_{self._debug_revision}"
        created = self.layout_loader.instantiate_template(
            "debug_text",
            self._debug_instance,
            values={
                "debug_canvas": self.debug_frame.getCanvas(),
                "debug_text": str(text or ""),
                "debug_width": debug_width,
                "debug_pos": (canvas_left + 0.02, 0, 0.30),
            },
        )
        self.debug_label = next(iter(created.values()))
        snap_debug_panel(self.debug_frame, self.debug_label)

    def _show_page(self):
        self._refresh_member_details()
        self._show_actions()
        self._print_new_combat_log()
        self._present_turn()

    def _show_actions(self):
        # Done is a temporary exit, not a combat-turn action.
        self.set_actions([("Done", self.handle_back)])

    def display(self):
        self._sync_layout()
        self._show_page()

    def _active_combatant(self):
        active_id = getattr(self._combat, "active_combatant_id", None)
        for combatant in getattr(self._combat, "combatants", ()) or ():
            if combatant.id == active_id:
                return combatant
        return None

    def _refresh_member_details(self):
        combatant = self._active_combatant()
        if combatant is None:
            self.member_label["text"] = "No combatant\nAC —   HP —/—"
            return
        name = getattr(combatant, "name", None) or "Unnamed"
        armor_class = getattr(combatant, "armor_class", None)
        if armor_class is None:
            armor_class = "—"
        current_hp = getattr(combatant, "current_hp", None)
        max_hp = getattr(combatant, "max_hp", None)
        hp = (
            f"{current_hp}/{max_hp}"
            if current_hp is not None and max_hp is not None
            else "—/—"
        )
        self.member_label["text"] = f"{name}\nAC {armor_class}   HP {hp}"

    def set_actions(self, actions):
        self.buttons.clear_items()
        for instance_name in self._button_instances:
            self.layout_loader.forget_instance(instance_name)
        self._button_instances.clear()
        for action in actions:
            if len(action) == 2:
                label, command = action
                arguments = []
            elif len(action) == 3:
                label, command, arguments = action
                if not isinstance(arguments, (tuple, list)):
                    arguments = [arguments]
            else:
                raise ValueError("Combat actions must be (label, command[, arguments]) tuples")
            self._button_revision += 1
            instance_name = f"combat_action_{self._button_revision}"
            self.layout_loader.instantiate_template(
                "action_button", instance_name,
                values={
                    "button_text": label,
                    "button_command": command,
                    "button_args": arguments,
                    "action_bar_parent": self.buttons,
                },
            )
            self._button_instances.append(instance_name)

    def advance(self):
        pass

    def handle_act(self):
        combat = self.client.complete_combat_turn()
        if combat is None:
            return
        self._combat = combat
        self.ui.play_cue("hit")
        self._print_new_combat_log()
        self._present_turn()
        self._refresh_member_details()

    def handle_end_combat(self):
        self.handle_back()

    def handle_back(self):
        messenger.send("combat_done")

    def destroy(self):
        if self._destroyed:
            return
        self._destroyed = True
        self.ignoreAll()
        self.base_window.taskMgr.remove(self._layout_task_name)
        if hasattr(self.ui, "remove_debug_listener"):
            self.ui.remove_debug_listener(self._append_debug_message)
        self.set_actions([])
        self._clear_turn_box()
        if self.debug_label is not None:
            self.debug_label.destroy()
            self.debug_label = None
        self._destroy_room_viewport()
        for widget in reversed(tuple(self.widgets.values())):
            if not widget.isEmpty():
                widget.destroy()
        self.layout_loader.widgets.clear()
        self.layout_loader.values.clear()
        self.layout_loader.templates.clear()
        self.widgets.clear()