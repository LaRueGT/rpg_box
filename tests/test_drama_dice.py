import math
import re
import statistics
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageOps

from panda3d.core import Filename, Loader, LoaderOptions

from tools import generate_drama_dice as dice


@pytest.fixture
def generated_dice(tmp_path):
    return dice.generate_assets(tmp_path)


def test_die_geometry_has_expected_numbered_faces_and_outward_planar_polygons():
    solids = {
        "d4": dice._tetrahedron(),
        "d6": dice._cube(),
        "d8": dice._octahedron(),
        "d10": dice._trapezohedron(),
        "d12": dice._dodecahedron(),
        "d20": dice._icosahedron(),
    }
    expected_face_sizes = {
        "d4": 3,
        "d6": 4,
        "d8": 3,
        "d10": 4,
        "d12": 5,
        "d20": 3,
    }

    for name, (vertices, faces) in solids.items():
        assert len(faces) == int(name[1:])
        assert all(len(face) == expected_face_sizes[name] for face in faces)
        for face in faces:
            center = dice._center(vertices[index] for index in face)
            normal = dice._normalize(
                dice._cross(
                    dice._sub(vertices[face[1]], vertices[face[0]]),
                    dice._sub(vertices[face[2]], vertices[face[0]]),
                )
            )
            assert dice._dot(normal, center) > 0
            distances = [
                abs(dice._dot(normal, dice._sub(vertices[index], vertices[face[0]])))
                for index in face
            ]
            assert max(distances) < 1e-6


def test_generated_asset_inventory_icons_and_numbered_face_atlases(generated_dice):
    assert len(generated_dice) == 33
    assert not any("d14" in path.name for path in generated_dice.values())
    assert not any(path.stem.startswith("d14") for path in generated_dice.values())
    textures = generated_dice["d4_icon"].parent
    expected_labels = {
        "d4": [str(value) for value in range(1, 5)],
        "d6": ["1", "6", "2", "5", "3", "4"],
        "d8": [str(value) for value in range(1, 9)],
        "d10": [str(value) for value in range(1, 11)],
        "d12": [str(value) for value in range(1, 13)],
        "d10_percentile_tens": [f"{value:02}" for value in range(0, 100, 10)],
        "d20": [str(value) for value in range(1, 21)],
    }
    mark = dice._rgb(dice.DEFAULT_MARK)

    for name, labels in expected_labels.items():
        with Image.open(textures / f"{name}_faces.png") as atlas:
            assert atlas.size == (
                4 * dice.TILE_SIZE,
                math.ceil(len(labels) / 4) * dice.TILE_SIZE,
            )
            assert atlas.mode == "RGB"
            pixels = atlas.load()
            for index in range(len(labels)):
                column, row = index % 4, index // 4
                exact_marks = sum(
                    pixels[x, y] == mark
                    for x in range(
                        column * dice.TILE_SIZE, (column + 1) * dice.TILE_SIZE
                    )
                    for y in range(row * dice.TILE_SIZE, (row + 1) * dice.TILE_SIZE)
                )
                assert exact_marks > 10, (
                    f"{name} face {labels[index]} has no clear marking"
                )

    icons = [generated_dice[f"{name}_icon"] for name in expected_labels]
    icons.extend((generated_dice["coinflip_icon"], generated_dice["percentile_icon"]))
    for path in icons:
        with Image.open(path) as icon:
            assert icon.size == (dice.ICON_SIZE, dice.ICON_SIZE)
            assert icon.mode == "RGBA"
            alpha = icon.getchannel("A")
            assert alpha.getextrema()[0] == 0
            assert alpha.getextrema()[1] == 255
            bounds = alpha.getbbox()
            assert bounds is not None
            assert bounds[0] > 0 and bounds[1] > 0
            assert bounds[2] < dice.ICON_SIZE and bounds[3] < dice.ICON_SIZE


def test_model_uvs_cover_the_correct_atlas_tiles(generated_dice):
    for name in ("d4", "d6", "d8", "d10", "d10_percentile_tens", "d12", "d20"):
        text = generated_dice[name].read_text(encoding="utf-8")
        pools = re.findall(r"<VertexPool> f(\d+) \{(.*?)\n  \}", text, re.DOTALL)
        assert pools
        atlas_height = Image.open(generated_dice[f"{name}_faces"]).height
        for index_text, contents in pools:
            index = int(index_text)
            uvs = [
                (float(u), float(v))
                for u, v in re.findall(r"<UV> \{ ([\d.]+) ([\d.]+) \}", contents)
            ]
            assert len(uvs) >= 3
            pixels = [
                (u * dice.TILE_SIZE * dice.ATLAS_COLUMNS, (1 - v) * atlas_height)
                for u, v in uvs
            ]
            tile_x = index % dice.ATLAS_COLUMNS * dice.TILE_SIZE
            tile_y = index // dice.ATLAS_COLUMNS * dice.TILE_SIZE
            assert all(
                tile_x < x < tile_x + dice.TILE_SIZE
                and tile_y < y < tile_y + dice.TILE_SIZE
                for x, y in pixels
            )
            assert sum(x for x, _ in pixels) / len(pixels) == pytest.approx(
                tile_x + dice.TILE_SIZE / 2, abs=0.01
            )
            assert sum(y for _, y in pixels) / len(pixels) == pytest.approx(
                tile_y + dice.TILE_SIZE / 2, abs=0.01
            )
            assert max(
                max(abs(x - tile_x - dice.TILE_SIZE / 2) for x, _ in pixels),
                max(abs(y - tile_y - dice.TILE_SIZE / 2) for _, y in pixels),
            ) == pytest.approx(0.39 * dice.TILE_SIZE, abs=0.01)


def test_d10_atlas_numbers_fit_inside_their_faces(generated_dice):
    vertices, faces = dice._trapezohedron()
    mark = dice._rgb(dice.DEFAULT_MARK)
    with Image.open(generated_dice["d10_faces"]) as atlas:
        for index, face in enumerate(faces):
            tile_x = index % dice.ATLAS_COLUMNS * dice.TILE_SIZE
            tile_y = index // dice.ATLAS_COLUMNS * dice.TILE_SIZE
            uvs = dice._face_uvs(vertices, face, tile_x, tile_y, atlas.height)
            polygon = [(u * atlas.width, (1 - v) * atlas.height) for u, v in uvs]
            mask = Image.new("1", atlas.size)
            ImageDraw.Draw(mask).polygon(polygon, fill=1)
            marked = 0
            for y in range(tile_y, tile_y + dice.TILE_SIZE):
                for x in range(tile_x, tile_x + dice.TILE_SIZE):
                    if atlas.getpixel((x, y)) == mark:
                        assert mask.getpixel((x, y)), f"d10 face {index + 1} is clipped"
                        marked += 1
            assert marked > 10


def test_roll_face_atlases_contain_every_recolorable_die_face(generated_dice):
    expected_labels = {
        "d4": [str(value) for value in range(1, 5)],
        "d6": ["1", "6", "2", "5", "3", "4"],
        "d8": [str(value) for value in range(1, 9)],
        "d10": [str(value) for value in range(1, 11)],
        "d10_percentile_tens": [f"{value:02}" for value in range(0, 100, 10)],
        "d12": [str(value) for value in range(1, 13)],
        "d20": [str(value) for value in range(1, 21)],
    }
    for name, labels in expected_labels.items():
        with Image.open(generated_dice[f"{name}_roll_faces"]) as atlas:
            rows = math.ceil(len(labels) / dice.ATLAS_COLUMNS)
            assert atlas.size == (
                dice.ATLAS_COLUMNS * dice.TILE_SIZE,
                rows * dice.TILE_SIZE,
            )
            assert atlas.mode == "RGBA"
            assert atlas.getchannel("A").getextrema() == (0, 255)
            for index, label in enumerate(labels):
                x = index % dice.ATLAS_COLUMNS * dice.TILE_SIZE
                y = index // dice.ATLAS_COLUMNS * dice.TILE_SIZE
                tile = atlas.crop((x, y, x + dice.TILE_SIZE, y + dice.TILE_SIZE))
                assert tile.getchannel("A").getbbox(), f"{name} face {label} is blank"
                assert dice._rgb(dice.DEFAULT_MARK) in [
                    color[:3]
                    for _, color in tile.getcolors(maxcolors=tile.width * tile.height)
                ], f"{name} face {label} has no visible mark"


def test_d6_opposite_faces_use_classic_pips(generated_dice):
    labels = (1, 6, 2, 5, 3, 4)
    mark = dice._rgb(dice.DEFAULT_MARK)
    with Image.open(generated_dice["d6_faces"]) as atlas:
        for index, value in enumerate(labels):
            tile_x = index % dice.ATLAS_COLUMNS * dice.TILE_SIZE
            tile_y = index // dice.ATLAS_COLUMNS * dice.TILE_SIZE
            for dx, dy in dice._pip_positions(value):
                x = round(tile_x + dice.TILE_SIZE * (0.5 + dx * 0.52))
                y = round(tile_y + dice.TILE_SIZE * (0.5 + dy * 0.52))
                assert atlas.getpixel((x, y)) == mark


def test_dice_palette_matches_the_mockup_with_violet_faces_and_pale_marks():
    body = dice._rgb(dice.DEFAULT_BODY)
    mark = dice._rgb(dice.DEFAULT_MARK)
    edge = dice._rgb(dice.DEFAULT_EDGE)

    assert body[2] > body[0]
    assert min(mark) > max(body)
    assert all(edge[index] > body[index] for index in range(3))


def test_quarter_faces_preserve_source_relief_and_transparent_coin_silhouettes(
    generated_dice,
):
    source_dir = (
        Path(__file__).resolve().parents[1] / "assets/textures/drama_dice/source"
    )
    for side in ("heads", "tails"):
        source_path = (
            source_dir
            / f"washington_quarter_{'obverse' if side == 'heads' else 'reverse'}.jpg"
        )
        with Image.open(source_path) as source:
            source_gray = ImageOps.grayscale(source.convert("RGB")).resize(
                (708, 708), Image.Resampling.LANCZOS
            )
            source_gray = ImageOps.autocontrast(source_gray, cutoff=0.5)

        with Image.open(generated_dice[f"coin_{side}"]) as coin:
            assert coin.mode == "RGBA"
            alpha = coin.getchannel("A")
            assert alpha.getextrema() == (0, 255)
            assert alpha.getbbox() == (30, 30, 738, 738)
            assert alpha.getpixel((384, 384)) == 255
            assert alpha.getpixel((0, 0)) == 0
            relief = coin.convert("RGB").crop((30, 30, 738, 738)).convert("L")

        source_values = []
        relief_values = []
        for y in range(4, 708, 8):
            for x in range(4, 708, 8):
                if (x - 353.5) ** 2 + (y - 353.5) ** 2 < 345**2:
                    source_values.append(source_gray.getpixel((x, y)))
                    relief_values.append(relief.getpixel((x, y)))
        assert statistics.correlation(source_values, relief_values) > 0.9


def test_quarter_faces_are_distinct_and_models_bind_their_textures(generated_dice):
    heads = generated_dice["coin_heads"]
    tails = generated_dice["coin_tails"]
    with Image.open(heads) as obverse, Image.open(tails) as reverse:
        assert obverse.mode == "RGBA"
        assert reverse.mode == "RGBA"
        assert obverse.getchannel("A").getextrema() == (0, 255)
        assert obverse.tobytes() != reverse.tobytes()

    model_text = generated_dice["coinflip"].read_text(encoding="utf-8")
    assert "<Texture> heads {" in model_text
    assert "<Texture> tails {" in model_text
    assert "<TRef> { heads }" in model_text
    assert "<TRef> { tails }" in model_text
    assert model_text.count("../../textures/drama_dice/") == 2


def test_generated_models_load_with_panda3d_and_reference_existing_textures(
    generated_dice,
):
    model_paths = sorted(generated_dice["coinflip"].parent.glob("*.egg"))
    assert {path.stem for path in model_paths} == {
        "coinflip",
        "d4",
        "d6",
        "d8",
        "d10",
        "d10_percentile_tens",
        "d12",
        "d20",
    }
    loader = Loader.getGlobalPtr()
    for model_path in model_paths:
        model = loader.loadSync(
            Filename.fromOsSpecific(str(model_path.resolve())), LoaderOptions()
        )
        assert model is not None, model_path
        text = model_path.read_text(encoding="utf-8")
        texture_paths = re.findall(r'^\s+"([^"\n]+\.png)"$', text, flags=re.MULTILINE)
        for relative_path in texture_paths:
            assert (model_path.parent / relative_path).resolve().is_file()


def test_recoloring_updates_icon_and_model_texture_assets(tmp_path, generated_dice):
    generated = dice.generate_assets(
        tmp_path / "custom",
        body_color="#204060",
        mark_color="#f0e0c0",
        edge_color="#123456",
        metal_color="#ab6133",
    )
    custom_rgb = dice._rgb("#204060")
    with Image.open(generated["d6_faces"]) as texture:
        assert custom_rgb in [
            color
            for _, color in texture.getcolors(maxcolors=texture.width * texture.height)
        ]
    with Image.open(generated["d6_roll_faces"]) as texture:
        assert dice._rgb("#f0e0c0") in [
            color[:3]
            for _, color in texture.getcolors(maxcolors=texture.width * texture.height)
        ]
        assert texture.tobytes() != Path(generated_dice["d6_roll_faces"]).read_bytes()
    with Image.open(generated["coin_heads"]) as heads:
        assert dice._rgb("#ab6133") in [
            color[:3] for color in heads.get_flattened_data()
        ]
    with Image.open(generated["d4_icon"]) as icon:
        with Image.open(generated_dice["d4_icon"]) as default_icon:
            assert icon.tobytes() != default_icon.tobytes()
    assert "<RGBA> { 1 1 1 1 }" in generated["d4"].read_text(encoding="utf-8")


def test_generation_is_byte_deterministic(generated_dice):
    generated_paths = tuple(generated_dice.values())
    before = {path: path.read_bytes() for path in generated_paths}
    dice.generate_assets(generated_dice["d4"].parents[3])
    assert all(path.read_bytes() == contents for path, contents in before.items())


def test_missing_only_generation_preserves_existing_assets_and_creates_missing_ones(
    tmp_path,
):
    generated = dice.generate_assets(tmp_path)
    icon = generated["d4_icon"]
    model = generated["d4"]
    missing_roll_faces = generated["d20_roll_faces"]
    icon.write_bytes(b"customized icon")
    model.write_text("customized model", encoding="utf-8")
    missing_roll_faces.unlink()

    regenerated = dice.generate_assets(tmp_path, missing_only=True)

    assert icon.read_bytes() == b"customized icon"
    assert model.read_text(encoding="utf-8") == "customized model"
    assert missing_roll_faces.is_file()
    assert regenerated["d4_icon"] == icon
