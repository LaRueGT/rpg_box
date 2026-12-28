"""Presentation-only tactical view for the combat test encounter."""

import math
from itertools import count
from pathlib import Path
import textwrap

from direct.showbase.DirectObject import DirectObject
from direct.showbase.MessengerGlobal import messenger
from direct.task import Task
from panda3d.core import (Filename, Geom, GeomNode, GeomTriangles, GeomVertexData,
                          GeomVertexFormat, GeomVertexWriter, Point2, Point3,
                          TransparencyAttrib)

from rules import adventure
from ui.layout import LayoutLoader, ui_layout_values
from ui.pages.exploration_page import RoomViewportMixin, TILE_SIZE


GRID_SIZE = 5
CAMERA_PITCH = -45
CAMERA_FOV = 55
GRID_SPAN = 10 * GRID_SIZE
CAMERA_DISTANCE = GRID_SPAN / (2 * math.tan(math.radians(CAMERA_FOV / 2)))
CAMERA_HEADING = -25
CAMERA_PAN_STEP = TILE_SIZE / 2
CAMERA_PAN_RANGE = GRID_SPAN / 2
CAMERA_COVERAGE_TOLERANCE = .02
CAMERA_FRAME_MARGIN = .97
CUTAWAY_ALPHA = .4
PARTY_OFFSETS = ((-GRID_SIZE / 2, -GRID_SIZE / 2),
                 (GRID_SIZE / 2, -GRID_SIZE / 2),
                 (-GRID_SIZE / 2, GRID_SIZE / 2),
                 (GRID_SIZE / 2, GRID_SIZE / 2))
PLAYER_MODELS = frozenset(("fighter", "thief", "wizard", "cleric"))
MODEL_DIR = Path(__file__).resolve().parents[3] / "assets" / "models"
LAYOUT_TASK_IDS = count()


class CombatPage(DirectObject, RoomViewportMixin):
    """Show a tactical viewport alongside combat text and contextual actions."""

    VIEWPORT_LAYOUT = "combat.xml"
    FLOOR_GRID_ENABLED = True
    GOLDEN_SPLIT = (math.sqrt(5) - 1) / 2
    PANEL_TOP = .86
    PANEL_BOTTOM = -.72
    PANEL_GAP = .035
    SCREEN_MARGIN = .06

    def __init__(self, base, ui, session, scene=None, texture_paths=None):
        DirectObject.__init__(self)
        self.base_window, self.ui, self.session = base, ui, session
        self.selected_member_index = 0
        self._destroyed = False
        self._combat_log = ""
        self._button_revision = 0
        self._button_instances = []
        self._layout_aspect = None
        self._framing_aspect = None
        self._combat_map = adventure.FIRST_ROOM_MAP
        self._layout_task_name = f"combat-layout-{next(LAYOUT_TASK_IDS)}"
        values = ui_layout_values(ui)
        values.update({"base_window": base, **self._layout_values(base.getAspectRatio())})
        self.layout_loader = LayoutLoader(self, ui, values=values)
        self.widgets = self.layout_loader.load("combat_page.xml")
        self.viewport_frame = self.widgets["viewport_frame"]
        self.text_frame = self.widgets["text_frame"]
        self.combat_title = self.widgets["combat_title"]
        self.member_label = self.widgets["member_label"]
        self.story_frame = self.widgets["story_frame"]
        self.buttons = self.widgets["buttons"]
        self.story_label = None
        self._init_room_viewport(base, ui, texture_paths, self.viewport_frame,
                                 self.VIEWPORT_LAYOUT)
        self._background_floor = self._build_background_floor(session.position)
        self._party_tokens = []
        self._opponent_token = None
        self._cutaway_walls = []
        self._make_cutaway_walls()
        self._build_tokens()
        self._configure_camera()
        self._sync_layout(base.getAspectRatio())
        self._bind_inputs()
        self.base_window.taskMgr.add(self._layout_update, self._layout_task_name)

    @classmethod
    def _layout_values(cls, aspect):
        screen_left = -aspect + cls.SCREEN_MARGIN
        screen_right = aspect - cls.SCREEN_MARGIN
        available_width = max(.5, screen_right - screen_left - cls.PANEL_GAP)
        viewport_width = available_width * cls.GOLDEN_SPLIT
        text_width = available_width - viewport_width
        content_left = .07
        content_right = max(content_left + .1, text_width - .07)
        story_width = max(10, int((content_right - content_left) * 19.5))
        return {
            "viewport_bounds": (0, viewport_width, cls.PANEL_BOTTOM, cls.PANEL_TOP),
            "viewport_pos": (screen_left, 0, 0),
            "text_bounds": (0, text_width, cls.PANEL_BOTTOM, cls.PANEL_TOP),
            "text_pos": (screen_left + viewport_width + cls.PANEL_GAP, 0, 0),
            "title_pos": (.07, 0, .74),
            "member_pos": (.07, 0, .55),
            "member_wordwrap": story_width,
            "story_bounds": (.04, text_width - .04, -.65, .40),
            "story_canvas_size": (content_left, content_right, -.8, .36),
            "story_width": story_width,
            "buttons_bounds": (0, screen_right - screen_left, -.1, .1),
            "buttons_pos": (screen_left, 0, -.88),
        }

    def _bind_inputs(self):
        self.accept("escape", self.handle_back)
        self.accept("arrow_up", self._select_member, [-1])
        self.accept("arrow_down", self._select_member, [1])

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
        self.text_frame["frameSize"] = values["text_bounds"]
        self.text_frame.setPos(*values["text_pos"])
        self.member_label.setPos(*values["member_pos"])
        self.member_label["text_wordwrap"] = values["member_wordwrap"]
        self.story_frame["frameSize"] = values["story_bounds"]
        self.buttons["frameSize"] = values["buttons_bounds"]
        self.buttons.setPos(*values["buttons_pos"])
        self.story_width = values["story_width"]
        self._layout_aspect = aspect
        if self.viewport_widget is not None:
            self.viewport_widget.sync_viewport()
            self._sync_camera_fov()
        if self._combat_log:
            self._set_story(self._combat_log)

    @staticmethod
    def _combat_camera_position(position):
        x, y = position
        pitch = math.radians(-CAMERA_PITCH)
        ground_offset = CAMERA_DISTANCE * math.cos(pitch)
        height = CAMERA_DISTANCE * math.sin(pitch)
        center_x = (x - 1) * TILE_SIZE - TILE_SIZE / 2
        center_y = (y - 1) * TILE_SIZE - TILE_SIZE / 2
        heading = math.radians(CAMERA_HEADING)
        return (center_x + ground_offset * math.sin(heading),
                center_y - ground_offset * math.cos(heading), height)

    def _sync_camera_fov(self):
        if self._camera is None:
            return
        lens = self._camera.node().getLens()
        aspect = lens.getAspectRatio()
        half_tangent = math.tan(math.radians(CAMERA_FOV / 2))
        if aspect >= 1:
            horizontal_fov = CAMERA_FOV
            vertical_fov = math.degrees(2 * math.atan(half_tangent / aspect))
        else:
            horizontal_fov = math.degrees(2 * math.atan(half_tangent * aspect))
            vertical_fov = CAMERA_FOV
        lens.setFov(horizontal_fov, vertical_fov)
        if self._framing_aspect is None or not math.isclose(
                aspect, self._framing_aspect, rel_tol=1e-4, abs_tol=1e-4):
            self._sync_camera_framing(aspect)

    @staticmethod
    def _camera_position_for_target(target):
        x, y = target
        pitch = math.radians(-CAMERA_PITCH)
        ground_offset = CAMERA_DISTANCE * math.cos(pitch)
        height = CAMERA_DISTANCE * math.sin(pitch)
        heading = math.radians(CAMERA_HEADING)
        return (x + ground_offset * math.sin(heading),
                y - ground_offset * math.cos(heading), height)

    def _set_camera_target(self, target):
        self._camera.setPos(*self._camera_position_for_target(target))
        self._camera.setHpr(CAMERA_HEADING, CAMERA_PITCH, 0)
        self._shadow_light.setPos(self._camera.getX() - 15, self._camera.getY() - 20, 35)
        self._shadow_light.lookAt(self._camera.getX(), self._camera.getY(), 0)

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
        center_x, center_y = self._cell_center(cell.position)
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
        center_x, center_y = self._cell_center(self.session.position)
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
        origin = self._cell_center(self.session.position)
        candidates = {origin}
        steps = int(CAMERA_PAN_RANGE / CAMERA_PAN_STEP)
        for x_step in range(-steps, steps + 1):
            for y_step in range(-steps, steps + 1):
                candidates.add((origin[0] + x_step * CAMERA_PAN_STEP,
                                origin[1] + y_step * CAMERA_PAN_STEP))
        for cell in self._combat_map.cells:
            center = self._cell_center(cell.position)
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
        target = self._choose_camera_target()
        self._set_camera_target(target)
        self._camera_target = target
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
        self._set_camera_target(self._cell_center(self.session.position))
        self._sync_camera_fov()

    def _make_cutaway_walls(self):
        for wall in self._room.getChildren():
            if not wall.getName().startswith("boundary-") or not wall.getName().endswith(("-south", "-west")):
                continue
            wall.setScale(1, 1, .5)
            wall.setShaderInput("surface_alpha", CUTAWAY_ALPHA)
            wall.setTransparency(TransparencyAttrib.MAlpha)
            wall.setDepthWrite(False)
            self._cutaway_walls.append(wall)

    @staticmethod
    def _make_token(parent, name, color, radius=1.15):
        segments = 24
        data = GeomVertexData(name, GeomVertexFormat.getV3(), Geom.UHStatic)
        vertices = GeomVertexWriter(data, "vertex")
        vertices.addData3(0, 0, 0)
        for step in range(segments + 1):
            angle = 2 * math.pi * step / segments
            vertices.addData3(math.cos(angle) * radius, math.sin(angle) * radius, 0)
        triangles = GeomTriangles(Geom.UHStatic)
        for index in range(1, segments + 1):
            triangles.addVertices(0, index, index + 1)
        triangles.closePrimitive()
        geom = Geom(data)
        geom.addPrimitive(triangles)
        node = GeomNode(name)
        node.addGeom(geom)
        token = parent.attachNewNode(node)
        token.setName(name)
        token.setColor(*color)
        token.setLightOff(1)
        token.setTwoSided(True)
        return token

    @staticmethod
    def _cell_center(position):
        x, y = position
        return ((x - 1) * TILE_SIZE - TILE_SIZE / 2,
                (y - 1) * TILE_SIZE - TILE_SIZE / 2)

    def _build_tokens(self):
        # These sample figures illustrate the test view; they are not rules-owned combatants.
        center_x, center_y = self._cell_center(self.session.position)
        members = self.session.party.members or [None]
        for index, member in enumerate(members):
            offset_x, offset_y = PARTY_OFFSETS[index % len(PARTY_OFFSETS)]
            name = getattr(member, "name", None) or "Party"
            model_name = getattr(member, "model", "fighter")
            if model_name not in PLAYER_MODELS:
                model_name = "fighter"
            path = MODEL_DIR / f"{model_name}.egg"
            token = self.base_window.loader.loadModel(str(Filename.fromOsSpecific(str(path))))
            if token is None or token.isEmpty():
                raise RuntimeError(f"Unable to load model: {path}")
            token.reparentTo(self._room)
            token.setName(f"combat-party-{index + 1}")
            token.setPos(center_x + offset_x, center_y + offset_y, .02)
            token.setScale(1.5)
            token.setLightOff(1)
            token.setShaderOff(1)
            token.setTag("model", model_name)
            token.setTag("combatant", name)
            self._party_tokens.append(token)

        opponent_cell = self._opponent_cell()
        if opponent_cell is not None:
            opponent_x, opponent_y = self._cell_center(opponent_cell)
            self._opponent_token = self._make_token(
                self._room, "combat-opponent-test-guard", (.9, .24, .2, 1), radius=1.4,
            )
            self._opponent_token.setPos(opponent_x, opponent_y, .1)
            self._opponent_token.setTag("combatant", "Test Guard")

    def _opponent_cell(self):
        x, y = self.session.position
        world_map = adventure.FIRST_ROOM_MAP
        for distance in range(1, world_map.bounds[3] - y + 1):
            position = (x, y + distance)
            if world_map.cell_at(position) is not None:
                return position
        available = [cell for cell in world_map.cells if cell.position != self.session.position]
        if not available:
            return None
        cell = min(available, key=lambda candidate: (
            abs(candidate.x - x) + abs(candidate.y - y), -candidate.y, candidate.x,
        ))
        return cell.position

    def _show_page(self):
        self._set_story(
            "COMBAT TEST\n"
            "A presentation-only encounter with a test guard.\n"
            "Select a party member with the up and down arrows.\n"
            "Movement, attacks, and combat rules are not active yet."
        )
        self._refresh_member_details()
        self._show_actions()

    def _show_actions(self):
        # Done is a temporary exit, not a combat-turn action.
        self.set_actions([("Done", self.handle_back)])

    def display(self):
        self._sync_layout()
        self._show_page()

    def _set_story(self, text):
        self._combat_log = str(text or "")
        if self.story_label is not None:
            self.story_label.destroy()
            self.story_label = None
        lines = self._combat_log.splitlines() or [""]
        wrapped_lines = sum(
            max(1, len(textwrap.wrap(line, width=self.story_width))) for line in lines
        )
        line_count = max(8, wrapped_lines + 1)
        content_left = .07
        content_right = max(content_left + .1, self.text_frame["frameSize"][1] - .07)
        self.story_frame["canvasSize"] = (
            content_left, content_right, .34 - line_count * .065, .36,
        )
        self.story_label = self.ui.make_label(
            self.story_frame.getCanvas(), self._combat_log, scale=self.ui.BODY,
            pos=(content_left + .02, 0, .32), wordwrap=self.story_width,
            color=self.ui.PAPER,
        )
        self.story_frame.verticalScroll["value"] = 0

    def _refresh_member_details(self):
        members = self.session.party.members
        if not members:
            self.selected_member_index = 0
            self.member_label["text"] = "No party member selected\nAC —   HP —/—"
            return
        self.selected_member_index = min(self.selected_member_index, len(members) - 1)
        member = members[self.selected_member_index]
        name = getattr(member, "name", None) or "Unnamed"
        armor_class = getattr(member, "armor_class", "—")
        current_hp = getattr(member, "current_hp", None)
        max_hp = getattr(member, "max_hp", None)
        hp = f"{current_hp}/{max_hp}" if current_hp is not None and max_hp is not None else "—/—"
        self.member_label["text"] = f"{name}\nAC {armor_class}   HP {hp}"

    def _select_member(self, offset):
        members = self.session.party.members
        if not members:
            self._refresh_member_details()
            return
        self.selected_member_index = max(
            0, min(self.selected_member_index + offset, len(members) - 1),
        )
        self._refresh_member_details()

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
                "combat_action", instance_name,
                values={
                    "button_text": label,
                    "button_command": command,
                    "button_args": arguments,
                },
            )
            self._button_instances.append(instance_name)

    def advance(self):
        pass

    def handle_back(self):
        messenger.send("combat_done")

    def destroy(self):
        if self._destroyed:
            return
        self._destroyed = True
        self.ignoreAll()
        self.base_window.taskMgr.remove(self._layout_task_name)
        self.set_actions([])
        if self.story_label is not None:
            self.story_label.destroy()
            self.story_label = None
        self._destroy_room_viewport()
        for widget in reversed(tuple(self.widgets.values())):
            if not widget.isEmpty():
                widget.destroy()
        self.layout_loader.widgets.clear()
        self.layout_loader.values.clear()
        self.layout_loader.templates.clear()
        self.widgets.clear()