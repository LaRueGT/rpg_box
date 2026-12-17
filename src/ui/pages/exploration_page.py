"""First-person 3D view for exploring the initial room."""

from pathlib import Path

from direct.showbase.MessengerGlobal import messenger
from panda3d.core import CardMaker, Filename, PandaNode, Texture, TextureStage

from rules import adventure
from tools.generate_textures import ensure_exit_doorway
from ui.gui import asset_path
from ui.pages.matte_menu_page import MatteMenu


ROOM_SIZE = 20
TILE_SIZE = 10
WALL_HEIGHT = 7
VIEW_HEIGHT = 480
EYE_HEIGHT = 1.65
SKY_BLUE = (.48, .72, .92, 1)
FACING_ORDER = ("north", "east", "south", "west")
FACING_OFFSETS = {
    "north": (0, 1),
    "east": (1, 0),
    "south": (0, -1),
    "west": (-1, 0),
}
CAMERA_HEADINGS = {
    "north": 0,
    "east": -90,
    "south": 180,
    "west": 90,
}


class ExplorationPage(MatteMenu):
    """Keep the encounter UI while rendering a small room in its art panel."""

    def __init__(self, base, ui, session, scene=None, texture_paths=None):
        super().__init__(base, ui, session, scene=scene)
        self._room = self.base_window.render.attachNewNode(PandaNode("exploration-room"))
        self._buffer = None
        self._camera = None
        self._viewport_texture = Texture("exploration-viewport")
        self._wall_textures = [
            self._load_texture(self._texture_path(texture_paths, "gray_brick", index))
            for index in range(2)
        ]
        self._exit_texture = self._load_texture(ensure_exit_doorway(
            self._texture_path(texture_paths, "gray_brick", 1)))
        self._exit_pending = False
        self._floor_textures = [
            self._load_texture(self._texture_path(texture_paths, "cobblestone_road", index))
            for index in range(2)
        ]
        self._build_room()
        self._build_viewport()
        self.accept("w", self._move_forward)
        self.accept("a", self._turn_left)
        self.accept("s", self._turn_around)
        self.accept("d", self._turn_right)

    @staticmethod
    def _texture_path(texture_paths, material, index):
        if texture_paths is not None:
            return texture_paths[material][index]
        return asset_path(f"{material}_{index + 1}.png")

    def _load_texture(self, path):
        if isinstance(path, Path):
            path = Filename.fromOsSpecific(str(path))
        texture = self.base_window.loader.loadTexture(str(path))
        if texture is None:
            raise RuntimeError(f"Unable to load exploration texture: {path}")
        texture.setMinfilter(Texture.FTLinear)
        texture.setMagfilter(Texture.FTLinear)
        return texture

    def _make_surface(self, name, frame, position, texture, heading=0, pitch=0,
                      texture_scale=(1, 1)):
        card = CardMaker(name)
        card.setFrame(*frame)
        surface = self._room.attachNewNode(card.generate())
        surface.setPos(*position)
        surface.setH(heading)
        surface.setP(pitch)
        surface.setTwoSided(True)
        surface.setTexture(texture, 1)
        surface.setTexScale(TextureStage.getDefault(), *texture_scale)
        return surface

    def _build_room(self):
        half_room = ROOM_SIZE / 2
        half_tile = TILE_SIZE / 2
        for row, y in enumerate((-half_tile, half_tile)):
            for column, x in enumerate((-half_tile, half_tile)):
                texture = self._floor_textures[(row + column) % len(self._floor_textures)]
                self._make_surface(
                    f"floor-{column}-{row}",
                    (-half_tile, half_tile, -half_tile, half_tile),
                    (x, y, 0), texture, pitch=-90,
                )

        wall_frame = (-half_room, half_room, 0, WALL_HEIGHT)
        for index, (position, heading) in enumerate((
            ((0, half_room, 0), 0),
            ((0, -half_room, 0), 0),
            ((half_room, 0, 0), 90),
            ((-half_room, 0, 0), 90),
        )):
            self._make_surface(
                f"wall-{index}", wall_frame, position,
                self._exit_texture if index == 1 else
                self._wall_textures[index % len(self._wall_textures)],
                heading=heading, texture_scale=(1, 1) if index == 1 else (2, 1),
            )

    def _build_viewport(self):
        frame = tuple(self.art_frame["frameSize"])
        viewport_width = round(
            VIEW_HEIGHT * (frame[1] - frame[0]) / (frame[3] - frame[2])
        )
        self._buffer = self.base_window.win.makeTextureBuffer(
            "exploration-viewport", viewport_width, VIEW_HEIGHT, self._viewport_texture,
        )
        if self._buffer is None:
            raise RuntimeError("Unable to create the exploration viewport")
        self._buffer.setSort(-1)
        self._buffer.setClearColorActive(True)
        self._buffer.setClearColor(SKY_BLUE)
        self._camera = self.base_window.makeCamera(self._buffer, scene=self._room)
        self._sync_view()
        lens = self._camera.node().getLens()
        lens.setFov(75)
        lens.setAspectRatio(viewport_width / VIEW_HEIGHT)

        self._art_card = self._buffer.getTextureCard()
        self._art_card.reparentTo(self.art_frame)
        self._art_card.setScale(
            (frame[1] - frame[0]) / 2,
            1,
            (frame[3] - frame[2]) / 2,
        )
        self._art_card.setPos(
            (frame[0] + frame[1]) / 2,
            0,
            (frame[2] + frame[3]) / 2,
        )

    def _sync_view(self):
        x, y = self.session.position
        self._camera.setPos(
            (x - 1) * TILE_SIZE - TILE_SIZE / 2,
            (y - 1) * TILE_SIZE - TILE_SIZE / 2,
            EYE_HEIGHT,
        )
        self._camera.setH(CAMERA_HEADINGS[self.session.facing])
        self.status_label["text"] = self._status_text()

    def _move_forward(self):
        x, y = self.session.position
        dx, dy = FACING_OFFSETS[self.session.facing]
        next_x, next_y = x + dx, y + dy
        room_tiles = ROOM_SIZE // TILE_SIZE
        if not (1 <= next_x <= room_tiles and 1 <= next_y <= room_tiles):
            if self.session.position == adventure.FIRST_ROOM_START and self.session.facing == "south":
                self._exit_pending = True
                self._set_story("The doorway leads back outside. Would you like to exit the room?")
                self.prompt["text"] = ""
                self.buttons.clear_items()
                self._add_button("Exit room", self.handle_choice, adventure.EXIT_ROOM_CHOICE)
            return
        self._dismiss_exit_prompt()
        self.session.position = (next_x, next_y)
        self._sync_view()

    def _turn_left(self):
        self._turn(-1)

    def _turn_right(self):
        self._turn(1)

    def _turn_around(self):
        self._turn(2)

    def _turn(self, offset):
        self._dismiss_exit_prompt()
        facing_index = FACING_ORDER.index(self.session.facing)
        self.session.facing = FACING_ORDER[(facing_index + offset) % len(FACING_ORDER)]
        self._sync_view()

    def _dismiss_exit_prompt(self):
        if self._exit_pending:
            self._exit_pending = False
            self._finished_pages = False
            self._show_page()

    def advance(self):
        if not self._exit_pending:
            super().advance()

    def handle_choice(self, choice):
        if self._exit_pending and choice == adventure.EXIT_ROOM_CHOICE:
            messenger.send("exploration_choice", [choice])

    def _set_art(self, art):
        """Keep the live 3D viewport in place instead of showing page art."""

    def destroy(self):
        if self._camera is not None:
            self._camera.removeNode()
            self._camera = None
        if self._buffer is not None:
            self.base_window.graphicsEngine.removeWindow(self._buffer)
            self._buffer = None
        if not self._room.isEmpty():
            self._room.removeNode()
        super().destroy()