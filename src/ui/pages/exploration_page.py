"""First-person 3D view for exploring the initial room."""

from pathlib import Path

from direct.showbase.MessengerGlobal import messenger
from PIL import Image
from panda3d.core import (
    AmbientLight,
    CardMaker,
    DirectionalLight,
    Filename,
    Geom,
    GeomVertexArrayFormat,
    GeomVertexFormat,
    GeomVertexWriter,
    InternalName,
    PandaNode,
    Shader,
    TextNode,
    Texture,
    TextureStage,
)

from protocol.requests import MoveForward, Search, Turn
from protocol.views import DIRECTION_OFFSETS
from tools.generate_textures import ensure_exit_doorway, make_normal_map
from ui.gui import asset_path
from ui.layout import LayoutLoader
from ui.pages.matte_menu_page import MatteMenu


TILE_SIZE = 10
SQUARES_PER_CELL = 3
GRID_SIZE = TILE_SIZE / SQUARES_PER_CELL
WALL_HEIGHT = 7
VIEW_HEIGHT = 480
EYE_HEIGHT = 1.65
SKY_BLUE = (0.48, 0.72, 0.92, 1)
FACING_OFFSETS = DIRECTION_OFFSETS
CAMERA_HEADINGS = {
    "north": 0,
    "east": -90,
    "south": 180,
    "west": 90,
}

SIGNPOST_MODEL = (
    Path(__file__).resolve().parents[3] / "assets/models/encounter_signpost.egg"
)

STONE_SHADER = Shader.make(
    Shader.SL_GLSL,
    vertex="""
#version 120
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ViewMatrix;
uniform mat3 p3d_NormalMatrix;
attribute vec4 p3d_Vertex;
attribute vec3 p3d_Normal;
attribute vec3 p3d_Tangent;
attribute vec3 p3d_Binormal;
attribute vec2 p3d_MultiTexCoord0;
varying vec2 uv;
varying vec3 normal, tangent, binormal, light_direction;
void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    uv = p3d_MultiTexCoord0;
    normal = normalize(p3d_NormalMatrix * p3d_Normal);
    tangent = normalize(p3d_NormalMatrix * p3d_Tangent);
    binormal = normalize(p3d_NormalMatrix * p3d_Binormal);
    light_direction = normalize((p3d_ViewMatrix * vec4(-15.0, -20.0, 35.0, 0.0)).xyz);
}
""",
    fragment="""
#version 120
uniform sampler2D p3d_Texture0;
uniform sampler2D p3d_Texture1;
uniform vec2 stone_uv_scale;
uniform float surface_alpha;
uniform float floor_grid;
uniform float floor_grid_scale;
varying vec2 uv;
varying vec3 normal, tangent, binormal, light_direction;
void main() {
    vec3 n = texture2D(p3d_Texture1, uv * stone_uv_scale).xyz * 2.0 - 1.0;
    vec3 face_normal = gl_FrontFacing ? normal : -normal;
    vec3 mapped = normalize(tangent * n.x + binormal * n.y + face_normal * n.z);
    float diffuse = max(dot(mapped, light_direction), 0.0);
    vec3 lighting = vec3(0.42) + vec3(0.85, 0.82, 0.76) * diffuse;
    vec4 stone = texture2D(p3d_Texture0, uv * stone_uv_scale);
    vec2 grid_distance = abs(fract(uv * floor_grid_scale + 0.5) - 0.5);
    float grid_line = 1.0 - smoothstep(0.012, 0.025, min(grid_distance.x, grid_distance.y));
    stone.rgb *= 1.0 - 0.65 * grid_line * floor_grid;
    gl_FragColor = stone * vec4(lighting, surface_alpha);
}
""",
)


class RoomViewportMixin:
    """Share the rendered room and viewport resources between adventure pages."""

    FLOOR_GRID_ENABLED = False
    FLOOR_GRID_SCALE = 2.0

    def _init_room_viewport(
        self, base, ui, texture_paths, viewport_parent, layout_name, world_map
    ):
        self.base_window = base
        self._world_map = world_map
        self.ui = ui
        self._room = self.base_window.render.attachNewNode(
            PandaNode("exploration-room")
        )
        self._buffer = None
        self._camera = None
        self._viewport_texture = None
        self.viewport_widget = None
        self._normal_maps = {}
        self._normal_stage = TextureStage("stone-normal")
        self._normal_stage.setMode(TextureStage.MNormal)
        self._wall_textures = [
            self._load_texture(self._texture_path(texture_paths, "gray_brick", index))
            for index in range(2)
        ]
        self._exit_texture = self._load_texture(
            ensure_exit_doorway(self._texture_path(texture_paths, "gray_brick", 1))
        )
        self._floor_textures = [
            self._load_texture(
                self._texture_path(texture_paths, "cobblestone_road", index)
            )
            for index in range(2)
        ]
        self._build_room()
        self._build_lighting()
        self._build_viewport_layout(viewport_parent, layout_name)

    @staticmethod
    def _texture_path(texture_paths, material, index):
        if texture_paths is not None:
            return texture_paths[material][index]
        return asset_path(f"textures/{material}_{index + 1}.png")

    def _load_texture(self, path):
        if isinstance(path, Path):
            path = Filename.fromOsSpecific(str(path))
        texture = self.base_window.loader.loadTexture(str(path))
        if texture is None:
            raise RuntimeError(f"Unable to load exploration texture: {path}")
        texture.setMinfilter(Texture.FTLinear)
        texture.setMagfilter(Texture.FTLinear)
        image = make_normal_map(path).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        normal = Texture("stone-normal")
        normal.setup2dTexture(
            image.width, image.height, Texture.TUnsignedByte, Texture.FRgb8
        )
        normal.setRamImageAs(image.tobytes(), "RGB")
        normal.setMinfilter(Texture.FTLinear)
        normal.setMagfilter(Texture.FTLinear)
        self._normal_maps[texture] = normal
        return texture

    def _make_surface(
        self,
        name,
        frame,
        position,
        texture,
        heading=0,
        pitch=0,
        texture_scale=(1, 1),
        floor_grid=0.0,
    ):
        card = CardMaker(name)
        card.setFrame(*frame)
        surface = self._room.attachNewNode(card.generate())
        geom = surface.node().modifyGeom(0)
        data = geom.modifyVertexData()
        vertex_format = GeomVertexFormat(data.getFormat())
        array = GeomVertexArrayFormat()
        array.addColumn(InternalName.getTangent(), 3, Geom.NTFloat32, Geom.CVector)
        array.addColumn(InternalName.getBinormal(), 3, Geom.NTFloat32, Geom.CVector)
        vertex_format.addArray(array)
        data.setFormat(GeomVertexFormat.registerFormat(vertex_format))
        tangent = GeomVertexWriter(data, "tangent")
        binormal = GeomVertexWriter(data, "binormal")
        for _ in range(data.getNumRows()):
            tangent.addData3(1, 0, 0)
            binormal.addData3(0, 0, 1)
        surface.setPos(*position)
        surface.setH(heading)
        surface.setP(pitch)
        surface.setTwoSided(True)
        surface.setTexture(texture, 1)
        surface.setTexture(self._normal_stage, self._normal_maps[texture], 1)
        surface.setShader(STONE_SHADER)
        surface.setShaderInput("stone_uv_scale", texture_scale)
        surface.setShaderInput("surface_alpha", 1.0)
        surface.setShaderInput("floor_grid", floor_grid)
        surface.setShaderInput("floor_grid_scale", float(self.FLOOR_GRID_SCALE))
        surface.setTexScale(TextureStage.getDefault(), *texture_scale)
        surface.setTexScale(self._normal_stage, *texture_scale)
        return surface

    def _build_lighting(self):
        lights = self._room.attachNewNode("exploration-lights")
        ambient = AmbientLight("exploration-ambient")
        ambient.setColor((0.42, 0.42, 0.42, 1))
        self._room.setLight(lights.attachNewNode(ambient))
        sun = DirectionalLight("exploration-shadow-light")
        sun.setColor((0.85, 0.82, 0.76, 1))
        sun.setShadowCaster(True, 1024, 1024)
        sun.getLens().setFilmSize(50, 50)
        sun.getLens().setNearFar(1, 100)
        self._shadow_light = lights.attachNewNode(sun)
        self._room.setLight(self._shadow_light)
        self._room.setShaderAuto()

    def _build_room(self):
        half_tile = TILE_SIZE / 2
        world_map = self._world_map
        occupied = {(cell.x, cell.y) for cell in world_map.cells}
        for cell in world_map.cells:
            x = (cell.x - 1) * TILE_SIZE - half_tile
            y = (cell.y - 1) * TILE_SIZE - half_tile
            texture = self._floor_textures[
                (cell.x + cell.y) % len(self._floor_textures)
            ]
            self._make_surface(
                f"floor-{cell.id}",
                (-half_tile, half_tile, -half_tile, half_tile),
                (x, y, 0),
                texture,
                pitch=-90,
                floor_grid=1.0 if self.FLOOR_GRID_ENABLED else 0.0,
            )

        wall_frame = (-half_tile, half_tile, 0, WALL_HEIGHT)
        for cell in world_map.cells:
            center_x = (cell.x - 1) * TILE_SIZE - half_tile
            center_y = (cell.y - 1) * TILE_SIZE - half_tile
            for direction, (dx, dy) in FACING_OFFSETS.items():
                kind = cell.boundaries[direction]
                if (cell.x + dx, cell.y + dy) in occupied:
                    if kind != "wall" or direction not in ("north", "east"):
                        continue
                elif kind == "open":
                    continue

                if direction == "north":
                    position, heading = (center_x, center_y + half_tile, 0), 0
                elif direction == "south":
                    position, heading = (center_x, center_y - half_tile, 0), 0
                elif direction == "east":
                    position, heading = (center_x + half_tile, center_y, 0), 90
                else:
                    position, heading = (center_x - half_tile, center_y, 0), 90

                is_doorway = kind == "doorway"
                texture = (
                    self._exit_texture
                    if is_doorway
                    else self._wall_textures[cell.id % len(self._wall_textures)]
                )
                self._make_surface(
                    f"boundary-{cell.id}-{direction}",
                    wall_frame,
                    position,
                    texture,
                    heading=heading,
                    texture_scale=(0.5, 1) if is_doorway else (1, 1),
                )

        for cell in world_map.cells:
            for item in cell.objects:
                model_path = (
                    Path(__file__).resolve().parents[3]
                    / "assets"
                    / "models"
                    / item.model
                )
                model = self.base_window.loader.loadModel(
                    str(Filename.fromOsSpecific(str(model_path)))
                )
                if model is None or model.isEmpty():
                    raise RuntimeError(f"Unable to load model: {model_path}")
                model.setName(item.id)
                model.reparentTo(self._room)
                lower, upper = model.getTightBounds()
                center_x, center_y = self._object_square_center(cell, item)
                model.setPos(
                    center_x - (lower.x + upper.x) / 2,
                    center_y - (lower.y + upper.y) / 2,
                    -lower.z,
                )

        for signpost in world_map.signposts:
            self._place_encounter_signpost(signpost)

    @staticmethod
    def _object_square_center(cell, item):
        cell_center_x = (cell.x - 1) * TILE_SIZE - TILE_SIZE / 2
        cell_center_y = (cell.y - 1) * TILE_SIZE - TILE_SIZE / 2
        square_x = getattr(item, "x", SQUARES_PER_CELL // 2)
        square_y = getattr(item, "y", SQUARES_PER_CELL // 2)
        offset = (SQUARES_PER_CELL - 1) / 2
        return (
            cell_center_x + (square_x - offset) * GRID_SIZE,
            cell_center_y + (square_y - offset) * GRID_SIZE,
        )

    def _place_encounter_signpost(self, signpost):
        x, y = signpost.position
        sign = self._room.attachNewNode(f"signpost-{signpost.id}")
        sign.setPos(
            (x - 1.5) * TILE_SIZE + signpost.offset[0],
            (y - 1.5) * TILE_SIZE + signpost.offset[1],
            0,
        )
        sign.setH(signpost.heading)
        if SIGNPOST_MODEL.is_file():
            model = self.base_window.loader.loadModel(
                str(Filename.fromOsSpecific(str(SIGNPOST_MODEL)))
            )
            if model is None or model.isEmpty():
                raise RuntimeError(f"Unable to load model: {SIGNPOST_MODEL}")
            model.reparentTo(sign)
        else:
            # Temporary in-scene stand-in until the authored model is available.
            for name, frame, color in (
                ("post", (-0.1, 0.1, 0, 1.75), (0.35, 0.18, 0.07, 1)),
                ("parchment", (-0.8, 0.8, 1.65, 2.75), (0.9, 0.8, 0.6, 1)),
            ):
                card = CardMaker(name)
                card.setFrame(*frame)
                part = sign.attachNewNode(card.generate())
                part.setColor(*color)
                part.setTwoSided(True)

        text = TextNode("signpost-label")
        text.setFont(self.ui.selection_font)
        text.setText(signpost.label)
        text.setAlign(TextNode.ACenter)
        text.setTextColor(0.12, 0.07, 0.03, 1)
        text.setWordwrap(8)
        label_node = sign.attachNewNode(text)
        lower, upper = label_node.getTightBounds()
        if lower is not None and upper is not None:
            width, height = upper.x - lower.x, upper.z - lower.z
            scale = min(
                0.4, 1.5 / width if width else 0.4, 1.0 / height if height else 0.4
            )
            label_node.setScale(scale)
            label_node.setPos(
                -(lower.x + upper.x) * scale / 2,
                -0.16,
                2.2 - (lower.z + upper.z) * scale / 2,
            )

    def _build_viewport_layout(self, viewport_parent, layout_name):
        self.viewport_layout = LayoutLoader(
            self,
            self.ui,
            values={
                "viewport_parent": viewport_parent,
                "base_window": self.base_window,
                "scene": self._room,
            },
        )
        self.viewport_widgets = self.viewport_layout.load(layout_name)
        self.viewport_widget = self.viewport_widgets["viewport"]
        self._buffer = self.viewport_widget._buffer
        self._camera = self.viewport_widget._camera
        self._viewport_texture = self.viewport_widget.texture

    @property
    def _art_card(self):
        viewport = getattr(self, "viewport_widget", None)
        if viewport is not None:
            return viewport._art_card
        return getattr(self, "_matte_art_card", None)

    @_art_card.setter
    def _art_card(self, card):
        self._matte_art_card = card

    def _destroy_room_viewport(self):
        if self.viewport_widget is not None:
            self.viewport_widget.destroy()
            self.viewport_widget = None
        self._buffer = None
        self._camera = None
        self._viewport_texture = None
        if getattr(self, "viewport_layout", None) is not None:
            self.viewport_layout.widgets.clear()
            self.viewport_layout.values.clear()
        if not self._room.isEmpty():
            self._room.removeNode()


class ExplorationPage(MatteMenu, RoomViewportMixin):
    """Keep the encounter UI while rendering a small room in its art panel."""

    VIEWPORT_LAYOUT = "exploration.xml"

    def __init__(self, base, ui, client, scene=None, texture_paths=None):
        world_map = client.world_map()
        if world_map is None:
            raise ValueError("Exploration needs an area with a map")
        super().__init__(base, ui, client, scene=scene or client.state.scene)
        self._exit_pending = False
        self._search_pending = False
        self._init_room_viewport(
            base, ui, texture_paths, self.art_frame, self.VIEWPORT_LAYOUT, world_map
        )
        self._sync_view()

    def _bind_inputs(self):
        super()._bind_inputs()
        self.accept("w", self._move_forward)
        self.accept("a", self._turn_left)
        self.accept("s", self._turn_around)
        self.accept("d", self._turn_right)

    def _sync_view(self):
        state = self.client.state
        x, y = state.position
        self._camera.setPos(
            (x - 1) * TILE_SIZE - TILE_SIZE / 2,
            (y - 1) * TILE_SIZE - TILE_SIZE / 2,
            EYE_HEIGHT,
        )
        self._camera.setH(CAMERA_HEADINGS[state.facing])
        self._shadow_light.setPos(
            self._camera.getX() - 15, self._camera.getY() - 20, 35
        )
        self._shadow_light.lookAt(self._camera.getX(), self._camera.getY(), 0)
        self._refresh_party_panel()
        self.status_label["text"] = self._status_text()

    def refresh_state(self):
        """Redraw from the client's latest state."""
        self._exit_pending = False
        self._sync_view()
        self.show_scene(self.client.state.scene)

    def _move_forward(self):
        response = self.client.send(MoveForward())
        if not response.accepted:
            return
        outcome = response.outcome
        if outcome.moved:
            self.ui.play_footstep()
            self._dismiss_exit_prompt()
            self._sync_view()
        if outcome.encounter_started is not None:
            messenger.send("encounter_started", [outcome.encounter_started])
            return
        if outcome.exit_available:
            self._exit_pending = True
            self._set_story(
                "The doorway leads back outside. Would you like to exit the room?"
            )
            self.prompt["text"] = ""
            self.buttons.clear_items()
            self._add_button("Exit room", self._leave_area)
            self._add_button("View", self._view_member)
            return
        self.show_scene(response.state.scene)

    def _turn_left(self):
        self._turn("left")

    def _turn_right(self):
        self._turn("right")

    def _turn_around(self):
        self._turn("around")

    def _turn(self, direction):
        if not self.client.send(Turn(direction)).accepted:
            return
        self._dismiss_exit_prompt()
        if self._search_pending:
            self._show_actions()
        self._sync_view()

    def _dismiss_exit_prompt(self):
        if self._exit_pending:
            self._exit_pending = False
            self._finished_pages = False
            self._show_page()

    def advance(self):
        pass

    def _show_page(self):
        super()._show_page()
        self._show_actions()

    def _show_actions(self):
        self._search_pending = False
        self.prompt["text"] = ""
        self.buttons.clear_items()
        self._add_button("Search", self._show_search_choices)
        self._add_button("Test Combat", self._request_test_combat)
        self._add_button("View", self._view_member)
        self._add_button("Encamp", self._request_camp)

    @staticmethod
    def _request_camp():
        messenger.send("camp_requested")

    @staticmethod
    def _request_test_combat():
        messenger.send("combat_test_requested")

    def _show_search_choices(self):
        if self.client.state.encounter is not None:
            return
        self._exit_pending = False
        self._search_pending = True
        self.buttons.clear_items()
        prompt = self.ui.make_label(
            self.buttons, "Search Where?", scale=self.ui.BUTTON, color=self.ui.PAPER,
        )
        self.buttons.addItem(prompt)
        for target in self.client.state.search_targets:
            self._add_button(target.label, self._search, target.value)
        self._add_button("View", self._view_member)

    def _search(self, target):
        if not self._search_pending:
            return
        response = self.client.send(Search(target))
        self._show_actions()
        self.status_label["text"] = self._status_text()
        if response.outcome.encounter_started is not None:
            messenger.send("encounter_started", [response.outcome.encounter_started])
        elif response.accepted:
            self._set_story("You find nothing.")

    def _leave_area(self):
        if self._exit_pending:
            messenger.send("exploration_exit_requested")

    def _set_art(self, art):
        """Keep the live 3D viewport in place instead of showing page art."""

    def destroy(self):
        self._destroy_room_viewport()
        super().destroy()
