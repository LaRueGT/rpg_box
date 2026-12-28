"""Presentation-only tactical view for the combat test encounter."""

import math
from pathlib import Path

from direct.showbase.MessengerGlobal import messenger
from panda3d.core import (Filename, Geom, GeomNode, GeomTriangles, GeomVertexData,
                          GeomVertexFormat, GeomVertexWriter, LineSegs,
                          TransparencyAttrib)

from rules import adventure
from ui.pages.exploration_page import ExplorationPage, TILE_SIZE


GRID_SIZE = 5
CAMERA_PITCH = -60
CAMERA_OFFSET = 18
CUTAWAY_ALPHA = .4
PARTY_OFFSETS = ((-GRID_SIZE / 2, -GRID_SIZE / 2),
                 (GRID_SIZE / 2, -GRID_SIZE / 2),
                 (-GRID_SIZE / 2, GRID_SIZE / 2),
                 (GRID_SIZE / 2, GRID_SIZE / 2))
PLAYER_MODELS = frozenset(("fighter", "thief", "wizard", "cleric"))
MODEL_DIR = Path(__file__).resolve().parents[3] / "assets" / "models"


class CombatPage(ExplorationPage):
    """Show a temporary grid-based combat composition over the exploration map."""

    VIEWPORT_LAYOUT = "combat.xml"

    def __init__(self, base, ui, session, scene=None, texture_paths=None):
        super().__init__(base, ui, session, scene=scene, texture_paths=texture_paths)
        self._party_tokens = []
        self._opponent_token = None
        self._cutaway_walls = []
        self._grid = None
        self._make_cutaway_walls()
        self._build_grid()
        self._build_tokens()
        self._configure_camera()

    def _bind_inputs(self):
        self.accept("enter", self.advance)
        self.accept("space", self.advance)
        self.accept("escape", self.handle_back)
        self.accept("arrow_up", self._select_member, [-1])
        self.accept("arrow_down", self._select_member, [1])

    @staticmethod
    def _combat_camera_position(position):
        x, y = position
        height = CAMERA_OFFSET * math.tan(math.radians(-CAMERA_PITCH))
        return ((x - 1) * TILE_SIZE - TILE_SIZE / 2,
                (y - 1) * TILE_SIZE - TILE_SIZE / 2 - CAMERA_OFFSET,
                height)

    def _configure_camera(self):
        self._camera.setPos(*self._combat_camera_position(self.session.position))
        self._camera.setH(0)
        self._camera.setP(CAMERA_PITCH)
        self._shadow_light.setPos(self._camera.getX() - 15, self._camera.getY() - 20, 35)
        self._shadow_light.lookAt(self._camera.getX(), self._camera.getY(), 0)

    def _make_cutaway_walls(self):
        for wall in self._room.getChildren():
            if not wall.getName().startswith("boundary-") or not wall.getName().endswith("-south"):
                continue
            wall.setScale(1, 1, .5)
            wall.setShaderInput("surface_alpha", CUTAWAY_ALPHA)
            wall.setTransparency(TransparencyAttrib.MAlpha)
            wall.setDepthWrite(False)
            self._cutaway_walls.append(wall)

    def _build_grid(self):
        lines = LineSegs("combat-grid")
        lines.setThickness(1.5)
        lines.setColor(.88, .86, .78, .68)
        for cell in adventure.FIRST_ROOM_MAP.cells:
            left = (cell.x - 1) * TILE_SIZE - TILE_SIZE / 2
            bottom = (cell.y - 1) * TILE_SIZE - TILE_SIZE / 2
            for step in range(0, TILE_SIZE + 1, GRID_SIZE):
                x = left + step
                y = bottom + step
                lines.moveTo(x, bottom, .025)
                lines.drawTo(x, bottom + TILE_SIZE, .025)
                lines.moveTo(left, y, .025)
                lines.drawTo(left + TILE_SIZE, y, .025)
        self._grid = self._room.attachNewNode(lines.create())
        self._grid.setName("combat-grid")
        self._grid.setLightOff(1)
        self._grid.setTransparency(TransparencyAttrib.MAlpha)
        self._grid.setDepthWrite(False)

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
        super()._show_page()
        self._set_story(
            "COMBAT TEST\n"
            "A presentation-only encounter with a test guard.\n"
            "Select a party member with the up and down arrows.\n"
            "Movement, attacks, and combat rules are not active yet."
        )
        self.prompt["text"] = "[ESC] DONE"

    def _show_actions(self):
        self.prompt["text"] = "[ESC] DONE"
        self.buttons.clear_items()
        self._add_button("Done", self.handle_back)

    def handle_back(self):
        messenger.send("combat_done")