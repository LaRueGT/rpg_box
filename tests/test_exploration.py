from dataclasses import replace

from direct.showbase.ShowBase import ShowBase
from direct.showbase.DirectObject import DirectObject
from direct.showbase.MessengerGlobal import messenger
import pytest
from panda3d.core import GeomVertexReader, PNMImage, loadPrcFileData

from model.game_session import GameSession
from model.party import Party
from rules import adventure, encounters
from tools.generate_textures import ensure_textures
from ui import gui
from ui.pages.exploration_page import (
    EYE_HEIGHT,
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
    try:
        ui = gui.GuiRoot(base)
        session = GameSession(Party())
        session.completed_encounters.add("test_guard")
        session.completed_encounters.add("first_room_treasure")
        session.area_id = adventure.FIRST_ROOM_ID
        session.position = adventure.FIRST_ROOM_START
        page = ExplorationPage(
            base, ui, session, scene=adventure.scene_for_session(session),
            texture_paths=textures,
        )
        pages.append(page)
        output_count = base.graphicsEngine.getNumWindows()
        page.display()
        assert "TIME  12:00 PM" in page.status_label["text"]
        base.graphicsEngine.renderFrame()

        rendered = PNMImage()
        assert page._buffer.getScreenshot(rendered)
        sample_x = page._buffer.getXSize() - 12
        sample_y = page._buffer.getYSize() // 2
        right_edge_pixel = tuple(rendered.getXel(sample_x, sample_y)) + (
            rendered.getAlpha(sample_x, sample_y),
        )
        assert max(abs(actual - expected) for actual, expected in
                   zip(right_edge_pixel, SKY_BLUE)) > .03

        surfaces = list(page._room.getChildren())
        assert len(surfaces) == 13
        chest = page._room.find("**/treasure-chest")
        assert not chest.isEmpty()
        chest_min, chest_max = chest.getTightBounds(page._room)
        assert chest_min.z == pytest.approx(0)
        assert (chest_min.y + chest_max.y) / 2 == pytest.approx(TILE_SIZE / 2)
        assert (chest_min.x + chest_max.x) / 2 == pytest.approx(TILE_SIZE / 2)
        floor_positions = {
            tuple(round(value) for value in surface.getPos(page._room))
            for surface in surfaces if surface.getName().startswith("floor-")
        }
        boundary_positions = {
            tuple(round(value) for value in surface.getPos(page._room))
            for surface in surfaces if surface.getName().startswith("boundary-")
        }
        assert floor_positions == {
            (-TILE_SIZE / 2, -TILE_SIZE / 2, 0),
            (-TILE_SIZE / 2, TILE_SIZE / 2, 0),
            (TILE_SIZE / 2, -TILE_SIZE / 2, 0),
            (TILE_SIZE / 2, TILE_SIZE / 2, 0),
        }
        assert boundary_positions == {
            (-TILE_SIZE, -TILE_SIZE / 2, 0),
            (-TILE_SIZE / 2, -TILE_SIZE, 0),
            (TILE_SIZE, -TILE_SIZE / 2, 0),
            (TILE_SIZE / 2, -TILE_SIZE, 0),
            (-TILE_SIZE, TILE_SIZE / 2, 0),
            (-TILE_SIZE / 2, TILE_SIZE, 0),
            (TILE_SIZE, TILE_SIZE / 2, 0),
            (TILE_SIZE / 2, TILE_SIZE, 0),
        }
        assert page._buffer.getXSize() > 0
        assert page._buffer.getYSize() == 480
        assert page._buffer.getXSize() & (page._buffer.getXSize() - 1)
        viewport_ratio = page._buffer.getXSize() / page._buffer.getYSize()
        art_left, art_right, art_bottom, art_top = page.art_frame["frameSize"]
        panel_ratio = (art_right - art_left) / (art_top - art_bottom)
        assert abs(viewport_ratio - panel_ratio) < .01
        assert page._camera.node().getLens().getAspectRatio() == pytest.approx(viewport_ratio)
        assert page._viewport_texture.getXSize() >= page._buffer.getXSize()
        geom = page._art_card.find("**/+GeomNode").node().getGeom(0)
        texcoords = GeomVertexReader(geom.getVertexData(), "texcoord")
        u_values = []
        while not texcoords.isAtEnd():
            u_values.append(texcoords.getData2f().x)
        assert max(u_values) == pytest.approx(
            page._buffer.getXSize() / page._viewport_texture.getXSize()
        )
        assert tuple(round(value, 3) for value in page._art_card.getTightBounds()[0]) == (
            round(art_left, 3), 0.0, round(art_bottom, 3),
        )
        assert tuple(round(value, 3) for value in page._art_card.getTightBounds()[1]) == (
            round(art_right, 3), 0.0, round(art_top, 3),
        )
        assert all(abs(actual - expected) < .001 for actual, expected in
                   zip(page._buffer.getClearColor(), SKY_BLUE))
        assert page._art_card.getTexture() == page._viewport_texture
        assert tuple(round(value, 2) for value in page._camera.getPos(base.render)) == (
            -TILE_SIZE / 2, -TILE_SIZE / 2, EYE_HEIGHT,
        )
        assert abs(page._camera.getH(base.render)) < .001
        assert output_count == base.graphicsEngine.getNumWindows() - 1

        def send_key(key, position, facing, heading):
            messenger.send(key)
            assert session.position == position
            assert session.facing == facing
            assert tuple(round(value, 2) for value in
                         page._camera.getPos(base.render)) == (
                (position[0] - 1) * TILE_SIZE - TILE_SIZE / 2,
                (position[1] - 1) * TILE_SIZE - TILE_SIZE / 2,
                EYE_HEIGHT,
            )
            assert page._camera.getH(base.render) == pytest.approx(heading)
            assert f"POS   {position[0]},{position[1]}" in page.status_label["text"]
            assert f"FACE  {facing.upper()}" in page.status_label["text"]

        send_key("a", (1, 1), "west", 90)
        send_key("d", (1, 1), "north", 0)
        send_key("s", (1, 1), "south", 180)
        base.graphicsEngine.renderFrame()
        doorway_view = PNMImage()
        assert page._buffer.getScreenshot(doorway_view)
        center = doorway_view.getXel(doorway_view.getXSize() // 2,
                                    doorway_view.getYSize() // 2)
        assert max(center) < .2
        received = []
        listener = DirectObject()
        listener.accept("encounter_started", received.append)
        send_key("w", (1, 1), "south", 180)
        assert received == ["room_exit"]
        assert session.area_id == adventure.FIRST_ROOM_ID
        assert encounters.resolve_encounter(session, "stay")
        listener.ignoreAll()
        send_key("s", (1, 1), "north", 0)
        assert not page._exit_pending
        assert page.buttons._items[0]["text"] == "Search"
        send_key("w", (1, 2), "north", 0)
        assert session.elapsed_seconds == 50
        assert "TIME  12:00 PM" in page.status_label["text"]
        assert "faint scratches" in page.story_label["text"].lower()
        send_key("w", (1, 2), "north", 0)
        send_key("d", (1, 2), "east", -90)
        send_key("w", (2, 2), "east", -90)
        assert "TIME  12:01 PM" in page.status_label["text"]
        send_key("w", (2, 2), "east", -90)
        send_key("d", (2, 2), "south", 180)
        send_key("w", (2, 1), "south", 180)
        send_key("d", (2, 1), "west", 90)
        send_key("w", (1, 1), "west", 90)
        send_key("w", (1, 1), "west", 90)
        send_key("s", (1, 1), "east", -90)
        send_key("w", (2, 1), "east", -90)

        page.destroy()
        ui.clear_gui()
        page = ExplorationPage(
            base, ui, session, scene=adventure.scene_for_session(session),
            texture_paths=textures,
        )
        pages.append(page)
        assert tuple(round(value, 2) for value in
                    page._camera.getPos(base.render)) == (5, -5, EYE_HEIGHT)
        assert page._camera.getH(base.render) == pytest.approx(-90)
        assert "POS   2,1" in page.status_label["text"]
        assert "FACE  EAST" in page.status_label["text"]

        session.position = (1, 1)
        session.facing = "north"
        page.destroy()
        messenger.send("w")
        assert session.position == (1, 1)
        assert session.facing == "north"
    finally:
        for existing_page in pages:
            existing_page.destroy()
        base.destroy()

    assert all(existing_page._buffer is None for existing_page in pages)
    assert all(existing_page._camera is None for existing_page in pages)
    assert all(existing_page._room.isEmpty() for existing_page in pages)


def test_search_choices_update_time_and_start_chest_encounter(tmp_path):
    textures = ensure_textures(tmp_path)
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    listener = DirectObject()
    try:
        ui = gui.GuiRoot(base)
        session = GameSession(Party(), area_id=adventure.FIRST_ROOM_ID, position=(2, 2))
        page = ExplorationPage(base, ui, session, texture_paths=textures)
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
        chest = next(button for button in page.buttons._items[1:]
                     if button["text"].lower() == "wooden chest")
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
    objects = cells[3].objects
    cells[3] = replace(cells[3], objects=())
    cells[0] = replace(cells[0], objects=objects)
    monkeypatch.setattr(adventure, "FIRST_ROOM_MAP", replace(world_map, cells=tuple(cells)))
    textures = ensure_textures(tmp_path)
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    page = None
    try:
        ui = gui.GuiRoot(base)
        page = ExplorationPage(base, ui, GameSession(Party()), texture_paths=textures)
        lower, upper = page._room.find("**/treasure-chest").getTightBounds(page._room)
        assert (lower.x + upper.x) / 2 == pytest.approx(-TILE_SIZE / 2)
        assert (lower.y + upper.y) / 2 == pytest.approx(-TILE_SIZE / 2)
        assert lower.z == pytest.approx(0)
    finally:
        if page is not None:
            page.destroy()
        base.destroy()