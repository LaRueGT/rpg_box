from dataclasses import replace

from direct.showbase.ShowBase import ShowBase
from direct.showbase.DirectObject import DirectObject
from direct.showbase.MessengerGlobal import messenger
import pytest
from panda3d.core import (
    GeomVertexReader,
    PNMImage,
    ShaderAttrib,
    Texture,
    loadPrcFileData,
)

from client_support import connect, room_session
from model.game_session import GameSession
from model.party import Party
from rules import adventure, encounter_rules, signposts
from tools.generate_textures import ensure_textures
from ui import gui
from ui.pages import exploration_page
from ui.pages.exploration_page import (
    EYE_HEIGHT,
    GRID_SIZE,
    SKY_BLUE,
    TILE_SIZE,
    ExplorationPage,
)


def test_exploration_page_renders_room_and_releases_viewport(tmp_path):
    textures = ensure_textures(tmp_path)
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    pages = []
    listener = DirectObject()
    try:
        ui = gui.GuiRoot(base)
        session = GameSession(Party())
        session.completed_encounters.add("test_guard")
        session.completed_encounters.add("first_room_treasure")
        session.area_id = adventure.FIRST_ROOM_ID
        session.position = adventure.FIRST_ROOM_START
        page = ExplorationPage(
            base,
            ui,
            connect(session),
            scene=adventure.scene_for_session(session),
            texture_paths=textures,
        )
        pages.append(page)
        # output_count = base.graphicsEngine.getNumWindows()
        page.display()
        assert "TIME  12:00 PM" in page.status_label["text"]
        combat_requests = []
        listener.accept("combat_test_requested", lambda: combat_requests.append(True))
        combat_button = next(
            button for button in page.buttons._items if button["text"] == "Test Combat"
        )
        combat_button["command"](*combat_button["extraArgs"])
        assert combat_requests == [True]
        base.graphicsEngine.renderFrame()

        assert page._room.getAttrib(ShaderAttrib).autoShader()
        assert page._shadow_light.node().isShadowCaster()
        floor = page._room.find("**/floor-*")
        assert floor.findTextureStage("stone-normal") is not None
        floor_grid_input = floor.getShaderInput("floor_grid")
        assert floor_grid_input.getVector().getX() == pytest.approx(0)
        assert not ExplorationPage.FLOOR_GRID_ENABLED
        vertex_format = floor.node().getGeom(0).getVertexData().getFormat()
        assert vertex_format.hasColumn("tangent")
        assert vertex_format.hasColumn("binormal")

        rendered = PNMImage()
        assert page._buffer.getScreenshot(rendered)
        flat_normal = Texture("flat-normal")
        flat_normal.setup2dTexture(1, 1, Texture.TUnsignedByte, Texture.FRgb8)
        flat_normal.setRamImageAs(bytes((128, 128, 255)), "RGB")
        for prefix in ("floor-", "boundary-"):
            surfaces = [
                surface
                for surface in page._room.getChildren()
                if surface.getName().startswith(prefix)
            ]
            for surface in surfaces:
                surface.setTexture(page._normal_stage, flat_normal, 2)
            base.graphicsEngine.renderFrame()
            base.graphicsEngine.renderFrame()
            without_normals = PNMImage()
            assert page._buffer.getScreenshot(without_normals)
            changed = sum(
                max(
                    abs(a - b)
                    for a, b in zip(rendered.getXel(x, y), without_normals.getXel(x, y))
                )
                > 0.03
                for y in range(0, rendered.getYSize(), 4)
                for x in range(0, rendered.getXSize(), 4)
            )
            assert changed > 100, (
                f"Only {changed} sampled pixels visibly changed for {prefix}"
            )
            for surface in surfaces:
                surface.clearTexture(page._normal_stage)
                surface.setTexture(
                    page._normal_stage, page._normal_maps[surface.getTexture()], 1
                )
            base.graphicsEngine.renderFrame()
            base.graphicsEngine.renderFrame()
        sample_x = page._buffer.getXSize() - 12
        sample_y = page._buffer.getYSize() // 2
        right_edge_pixel = tuple(rendered.getXel(sample_x, sample_y)) + (
            rendered.getAlpha(sample_x, sample_y),
        )
        assert (
            max(
                abs(actual - expected)
                for actual, expected in zip(right_edge_pixel, SKY_BLUE)
            )
            > 0.03
        )

        surfaces = list(page._room.getChildren())
        assert (
            len([node for node in surfaces if node.getName().startswith("floor-")])
            == 36
        )
        for encounter_id, label, position in (
            ("test_guard", "Test Character", (8, 15, 0)),
            ("first_room_treasure", "Treasure", (18, 45, 0)),
            ("rocks_fall", "Rocks Fall", (8, 75, 0)),
            ("test_coinflip", "Coin Flip", (8, 145, 0)),
            ("test_d4", "D4 Roll", (-2, 145, 0)),
            ("test_d6", "D6 Roll", (18, 145, 0)),
            ("test_d8", "D8 Roll", (-2, 155, 0)),
            ("test_d10", "D10 Roll", (18, 155, 0)),
            ("test_d12", "D12 Roll", (-2, 165, 0)),
            ("test_d20", "D20 Roll", (8, 165, 0)),
            ("test_percentile", "Percentile", (18, 165, 0)),
        ):
            sign = page._room.find(f"**/signpost-{encounter_id}")
            assert tuple(sign.getPos()) == pytest.approx(position)
            assert sign.getH() == 0
            text = sign.find("**/signpost-label")
            assert text.node().getText() == label
            assert text.node().getFont() == ui.selection_font
            assert text.getY(sign) == pytest.approx(-0.16)
            lower, upper = text.getTightBounds(sign)
            assert -0.8 <= lower.x <= upper.x <= 0.8
            assert 1.65 <= lower.z <= upper.z <= 2.75
        chest = page._room.find("**/treasure-chest")
        stall = page._room.find("**/market-stall")
        stall_center = (1.5 * TILE_SIZE + GRID_SIZE, 10.5 * TILE_SIZE + GRID_SIZE)
        chest_center = (1.5 * TILE_SIZE + GRID_SIZE, 4.5 * TILE_SIZE + GRID_SIZE)
        bed_center = (-0.5 * TILE_SIZE - GRID_SIZE, 8.5 * TILE_SIZE - GRID_SIZE)
        assert not stall.isEmpty()
        assert tuple(stall.getPos()) == pytest.approx((*stall_center, 0))
        assert not chest.isEmpty()
        bed_min, bed_max = page._room.find("**/bed").getTightBounds(page._room)
        assert bed_min.z == pytest.approx(0)
        assert (bed_min.x + bed_max.x) / 2 == pytest.approx(bed_center[0])
        assert (bed_min.y + bed_max.y) / 2 == pytest.approx(bed_center[1])
        chest_min, chest_max = chest.getTightBounds(page._room)
        assert chest_min.z == pytest.approx(0)
        assert (chest_min.y + chest_max.y) / 2 == pytest.approx(chest_center[1])
        assert (chest_min.x + chest_max.x) / 2 == pytest.approx(chest_center[0])
        floor_positions = {
            tuple(round(value) for value in surface.getPos(page._room))
            for surface in surfaces
            if surface.getName().startswith("floor-")
        }
        boundary_positions = {
            tuple(round(value) for value in surface.getPos(page._room))
            for surface in surfaces
            if surface.getName().startswith("boundary-")
        }
        positions = (
            {(2, y) for y in range(1, 10)}
            | {(x, y) for x in range(1, 4) for y in range(4, 7)}
            | {(x, y) for x in range(1, 4) for y in range(10, 13)}
            | {(2, y) for y in range(13, 16)}
            | {(x, y) for x in range(1, 4) for y in range(16, 19)}
        )
        assert floor_positions == {
            ((x - 1.5) * TILE_SIZE, (y - 1.5) * TILE_SIZE, 0) for x, y in positions
        }
        assert boundary_positions == {
            ((x - 1.5 + dx / 2) * TILE_SIZE, (y - 1.5 + dy / 2) * TILE_SIZE, 0)
            for x, y in positions
            for dx, dy in ((0, 1), (1, 0), (0, -1), (-1, 0))
            if (x + dx, y + dy) not in positions
        }
        assert page._buffer.getXSize() > 0
        assert page._buffer.getYSize() == 480
        assert page.viewport_widget.getParent() == page.art_frame
        assert page.viewport_widget.fill_parent
        assert page._buffer.getXSize() & (page._buffer.getXSize() - 1)
        viewport_ratio = page._buffer.getXSize() / page._buffer.getYSize()
        art_left, art_right, art_bottom, art_top = page.art_frame["frameSize"]
        panel_ratio = (art_right - art_left) / (art_top - art_bottom)
        assert abs(viewport_ratio - panel_ratio) < 0.01
        assert page._camera.node().getLens().getAspectRatio() == pytest.approx(
            viewport_ratio
        )
        assert page._viewport_texture.getXSize() >= page._buffer.getXSize()
        geom = page._art_card.find("**/+GeomNode").node().getGeom(0)
        texcoords = GeomVertexReader(geom.getVertexData(), "texcoord")
        u_values = []
        while not texcoords.isAtEnd():
            u_values.append(texcoords.getData2f().x)
        assert max(u_values) == pytest.approx(
            page._buffer.getXSize() / page._viewport_texture.getXSize()
        )
        assert tuple(
            round(value, 3) for value in page._art_card.getTightBounds()[0]
        ) == (
            round(art_left, 3),
            0.0,
            round(art_bottom, 3),
        )
        assert tuple(
            round(value, 3) for value in page._art_card.getTightBounds()[1]
        ) == (
            round(art_right, 3),
            0.0,
            round(art_top, 3),
        )
        assert all(
            abs(actual - expected) < 0.001
            for actual, expected in zip(page._buffer.getClearColor(), SKY_BLUE)
        )
        assert page._art_card.getTexture() == page._viewport_texture
        assert tuple(round(value, 2) for value in page._camera.getPos(base.render)) == (
            TILE_SIZE / 2,
            -TILE_SIZE / 2,
            EYE_HEIGHT,
        )
        assert abs(page._camera.getH(base.render)) < 0.001
        # Revisit the graphics window count check later.
        # assert output_count == base.graphicsEngine.getNumWindows() - 2

        def send_key(key, position, facing, heading):
            messenger.send(key)
            assert session.position == position
            assert session.facing == facing
            assert tuple(
                round(value, 2) for value in page._camera.getPos(base.render)
            ) == (
                (position[0] - 1) * TILE_SIZE - TILE_SIZE / 2,
                (position[1] - 1) * TILE_SIZE - TILE_SIZE / 2,
                EYE_HEIGHT,
            )
            assert page._camera.getH(base.render) == pytest.approx(heading)
            assert f"POS   {position[0]},{position[1]}" in page.status_label["text"]
            assert f"FACE  {facing.upper()}" in page.status_label["text"]

        send_key("a", (2, 1), "west", 90)
        send_key("d", (2, 1), "north", 0)
        send_key("s", (2, 1), "south", 180)
        base.graphicsEngine.renderFrame()
        doorway_view = PNMImage()
        assert page._buffer.getScreenshot(doorway_view)
        center = doorway_view.getXel(
            doorway_view.getXSize() // 2, doorway_view.getYSize() // 2
        )
        assert max(center) < 0.2
        received = []
        listener = DirectObject()
        listener.accept("encounter_started", received.append)
        send_key("w", (2, 1), "south", 180)
        assert received == ["room_exit"]
        assert session.area_id == adventure.FIRST_ROOM_ID
        assert encounter_rules.resolve_encounter(session, "stay")
        listener.ignoreAll()
        send_key("s", (2, 1), "north", 0)
        assert not page._exit_pending
        assert page.buttons._items[0]["text"] == "Search"
        send_key("w", (2, 2), "north", 0)
        assert session.elapsed_seconds == 50
        assert "TIME  12:00 PM" in page.status_label["text"]
        assert "hallway" in page.story_label["text"].lower()
        send_key("w", (2, 3), "north", 0)
        assert "TIME  12:01 PM" in page.status_label["text"]
        send_key("d", (2, 3), "east", -90)
        send_key("w", (2, 3), "east", -90)
        send_key("a", (2, 3), "north", 0)
        send_key("w", (2, 4), "north", 0)
        send_key("d", (2, 4), "east", -90)
        send_key("w", (3, 4), "east", -90)
        send_key("w", (3, 4), "east", -90)
        send_key("s", (3, 4), "west", 90)
        send_key("w", (2, 4), "west", 90)

        page.destroy()
        ui.clear_gui()
        page = ExplorationPage(
            base,
            ui,
            connect(session),
            scene=adventure.scene_for_session(session),
            texture_paths=textures,
        )
        pages.append(page)
        assert tuple(round(value, 2) for value in page._camera.getPos(base.render)) == (
            5,
            25,
            EYE_HEIGHT,
        )
        assert page._camera.getH(base.render) == pytest.approx(90)
        assert "POS   2,4" in page.status_label["text"]
        assert "FACE  WEST" in page.status_label["text"]

        session.position = (2, 1)
        session.facing = "north"
        page.destroy()
        messenger.send("w")
        assert session.position == (2, 1)
        assert session.facing == "north"
    finally:
        listener.ignoreAll()
        for existing_page in pages:
            existing_page.destroy()
        base.destroy()

    assert all(existing_page._buffer is None for existing_page in pages)
    assert all(existing_page._camera is None for existing_page in pages)
    assert all(existing_page._viewport_texture is None for existing_page in pages)
    assert all(existing_page._room.isEmpty() for existing_page in pages)


def test_search_choices_update_time_and_start_chest_encounter(tmp_path):
    textures = ensure_textures(tmp_path)
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    listener = DirectObject()
    try:
        ui = gui.GuiRoot(base)
        session = GameSession(Party(), area_id=adventure.FIRST_ROOM_ID, position=(3, 6))
        page = ExplorationPage(base, ui, connect(session), texture_paths=textures)
        page.display()
        received = []
        listener.accept("encounter_started", received.append)
        button = page.buttons._items[0]
        button["command"](*button["extraArgs"])
        assert page.buttons._items[0]["text"] == "Search Where?"
        choices = {button["text"].lower(): button for button in page.buttons._items[1:]}
        assert "floor" in choices and "wooden chest" in choices
        choices["floor"]["command"](*choices["floor"]["extraArgs"])
        assert session.elapsed_seconds == 600
        assert "TIME  12:10 PM" in page.status_label["text"]
        assert not received
        page._show_search_choices()
        chest = next(
            button
            for button in page.buttons._items[1:]
            if button["text"].lower() == "wooden chest"
        )
        chest["command"](*chest["extraArgs"])
        assert session.elapsed_seconds == 1200
        assert received == ["first_room_treasure"]
    finally:
        listener.ignoreAll()
        if page is not None:
            page.destroy()
        base.destroy()


def test_model_placement_follows_map_cell(tmp_path, monkeypatch):
    world_map = adventure.FIRST_ROOM_MAP
    cells = list(world_map.cells)
    chest_index = next(i for i, cell in enumerate(cells) if cell.position == (3, 6))
    objects = cells[chest_index].objects
    cells[chest_index] = replace(cells[chest_index], objects=())
    cells[0] = replace(cells[0], objects=objects)
    monkeypatch.setattr(
        adventure, "FIRST_ROOM_MAP", replace(world_map, cells=tuple(cells))
    )
    textures = ensure_textures(tmp_path)
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    try:
        ui = gui.GuiRoot(base)
        page = ExplorationPage(base, ui, connect(room_session()), texture_paths=textures)
        lower, upper = page._room.find("**/treasure-chest").getTightBounds(page._room)
        assert (lower.x + upper.x) / 2 == pytest.approx(TILE_SIZE / 2 + GRID_SIZE)
        assert (lower.y + upper.y) / 2 == pytest.approx(-TILE_SIZE / 2 + GRID_SIZE)
        assert lower.z == pytest.approx(0)
        sign = page._room.find("**/signpost-first_room_treasure")
        assert tuple(sign.getPos()) == pytest.approx((8, -5, 0))
    finally:
        if page is not None:
            page.destroy()
        base.destroy()


def test_custom_signpost_uses_model_and_fits_long_label(tmp_path, monkeypatch):
    model_path = exploration_page.SIGNPOST_MODEL.with_name("treasure_chest.egg")
    monkeypatch.setattr(exploration_page, "SIGNPOST_MODEL", model_path)
    monkeypatch.setattr(
        signposts,
        "ENCOUNTER_SIGNPOSTS",
        (
            ("rocks_fall", "A very long warning about falling rocks", (-2, 1), 90),
            ("missing", "Not placed", (0, 0), 0),
        ),
    )
    textures = ensure_textures(tmp_path)
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    try:
        ui = gui.GuiRoot(base)
        page = ExplorationPage(base, ui, connect(room_session()), texture_paths=textures)
        sign = page._room.find("**/signpost-rocks_fall")
        assert tuple(sign.getPos()) == pytest.approx((3, 76, 0))
        assert sign.getH() == pytest.approx(90)
        assert sign.find("**/parchment").isEmpty()
        assert sign.getNumChildren() == 2
        assert page._room.find("**/signpost-missing").isEmpty()
        text = sign.find("**/signpost-label")
        lower, upper = text.getTightBounds(sign)
        assert -0.8 <= lower.x <= upper.x <= 0.8
        assert 1.65 <= lower.z <= upper.z <= 2.75
    finally:
        if page is not None:
            page.destroy()
        base.destroy()
