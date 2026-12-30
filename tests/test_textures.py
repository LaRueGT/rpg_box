from types import SimpleNamespace

from PIL import Image

from tools.generate_textures import ensure_exit_doorway, ensure_textures
from tools import generate_textures
from master_fsm import MasterFSM
import adventure_fsm
from rules import adventure


def test_default_textures_and_doorway_create_category_directories(tmp_path, monkeypatch):
    monkeypatch.setattr(generate_textures, "__file__",
                        str(tmp_path / "src" / "tools" / "generator.py"))
    textures = ensure_textures(variants=1)
    directory = tmp_path / "assets" / "textures"
    assert all(path.parent == directory and path.is_file()
               for paths in textures.values() for path in paths)
    doorway = ensure_exit_doorway(textures["gray_brick"][0])
    assert doorway == tmp_path / "assets" / "textures" / "room_exit_doorway.png"
    assert doorway.is_file()


def test_generated_world_textures_have_two_distinct_tiling_variants(tmp_path):
    textures = ensure_textures(tmp_path)

    assert set(textures) == {"gray_brick", "cobblestone_road"}
    for paths in textures.values():
        assert len(paths) == 2
        images = [Image.open(path).convert("RGB") for path in paths]
        assert all(image.size == (512, 512) for image in images)
        assert images[0].tobytes() != images[1].tobytes()

    bricks = [Image.open(path).convert("L") for path in textures["gray_brick"]]
    cobbles = [Image.open(path).convert("L") for path in textures["cobblestone_road"]]
    assert sum(bricks[0].get_flattened_data()) / (512 * 512) \
        > sum(cobbles[0].get_flattened_data()) / (512 * 512)
    assert max(cobbles[0].get_flattened_data()) < 128


def test_generated_texture_edges_join_without_large_color_jumps(tmp_path):
    textures = ensure_textures(tmp_path)
    for paths in textures.values():
        for path in paths:
            image = Image.open(path).convert("L")
            horizontal_seam = [
                abs(image.getpixel((0, y)) - image.getpixel((511, y)))
                for y in range(512)
            ]
            vertical_seam = [
                abs(image.getpixel((x, 0)) - image.getpixel((x, 511)))
                for x in range(512)
            ]
            assert max(horizontal_seam) < 40
            assert max(vertical_seam) < 40


def test_normal_map_has_relief_and_wraps_at_texture_edges(tmp_path):
    path = ensure_textures(tmp_path, variants=1)["gray_brick"][0]
    normal = generate_textures.make_normal_map(path)
    assert normal.size == (512, 512)
    assert normal.getpixel((0, 0))[2] > 128
    assert len(set(normal.get_flattened_data())) > 10
    flat = Image.new("RGB", (8, 8), (90, 90, 90))
    flat.save(tmp_path / "flat.png")
    assert set(generate_textures.make_normal_map(tmp_path / "flat.png").get_flattened_data()) == {(128, 128, 255)}


def test_generated_assets_are_preserved_and_missing_texture_is_recreated(tmp_path):
    textures = ensure_textures(tmp_path)
    existing = textures["gray_brick"][0]
    existing.write_bytes(b"keep")
    missing = textures["cobblestone_road"][0]
    missing.unlink()

    ensure_textures(tmp_path)

    assert existing.read_bytes() == b"keep"
    assert Image.open(missing).size == (512, 512)


def test_exit_doorway_uses_matching_wall_and_reaches_floor(tmp_path):
    brick_path = ensure_textures(tmp_path)["gray_brick"][1]
    path = ensure_exit_doorway(brick_path)
    assert path == tmp_path / "room_exit_doorway.png"
    with Image.open(brick_path) as brick, Image.open(path) as doorway:
        assert doorway.size == (1024, 512)
        assert doorway.getpixel((700, 200)) == brick.getpixel((188, 200))
        assert doorway.getpixel((256, 511)) == (22, 23, 25)
        assert doorway.getpixel((512, 200)) == brick.getpixel((0, 200))
    assert ensure_exit_doorway(brick_path) == path


def test_adventuring_generates_textures_before_transition(monkeypatch):
    calls = []
    monkeypatch.setattr(adventure_fsm, "ensure_textures", lambda: calls.append("textures"))
    fsm = object.__new__(MasterFSM)
    fsm.adventure_party = type("PartyStub", (), {"members": [object()]})()
    fsm.game_session = SimpleNamespace(area_id=adventure.DUNGEON_ENTRANCE_ID,
                                       active_encounter_id=None, pending_treasure=None,
                                       pending_shop=None)
    fsm.request = lambda state: calls.append(state)

    fsm.main_begin_adventuring()

    assert calls == ["textures", "Encounter"]


def test_adventuring_without_party_does_not_generate_textures(monkeypatch):
    calls = []
    monkeypatch.setattr(adventure_fsm, "ensure_textures", lambda: calls.append("textures"))
    fsm = object.__new__(MasterFSM)
    fsm.adventure_party = type("PartyStub", (), {"members": []})()
    fsm.request = lambda state: calls.append(state)

    fsm.main_begin_adventuring()

    assert calls == []