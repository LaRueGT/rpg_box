"""Generate transparent drama-dice icons, face textures, and Panda3D models."""

from __future__ import annotations

import argparse
import itertools
import math
from pathlib import Path
from typing import Iterable

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps


ROOT = Path(__file__).resolve().parents[2]
TEXTURE_DIR = Path("assets/textures/drama_dice")
MODEL_DIR = Path("assets/models/drama_dice")
FONT_PATH = ROOT / "fonts" / "EBGaramond-VariableFont_wght.ttf"
COIN_SOURCE_DIR = ROOT / TEXTURE_DIR / "source"
ICON_SIZE = 512
TILE_SIZE = 256
ATLAS_COLUMNS = 4
COIN_TEXTURE_SIZE = 768
COIN_FACE_DIAMETER = 708
COIN_FACE_MARGIN = (COIN_TEXTURE_SIZE - COIN_FACE_DIAMETER) // 2
DEFAULT_BODY = "#514d63"
DEFAULT_MARK = "#e6e1ef"
DEFAULT_EDGE = "#aaa4bc"
DEFAULT_METAL = "#b8b8b5"

Color = tuple[int, int, int]
Point = tuple[float, float, float]
Face = tuple[int, ...]


def _rgb(value: str) -> Color:
    value = value.removeprefix("#")
    if len(value) != 6:
        raise ValueError(f"Expected a six-digit hex color, got {value!r}")
    try:
        return tuple(int(value[index : index + 2], 16) for index in (0, 2, 4))  # type: ignore[return-value]
    except ValueError as exc:
        raise ValueError(f"Invalid hex color {value!r}") from exc


def _shade(color: Color, amount: float) -> Color:
    return tuple(max(0, min(255, round(channel * amount))) for channel in color)  # type: ignore[return-value]


def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_PATH), size=size)


def _draw_fitted_text(
    image: Image.Image,
    label: str,
    center: tuple[float, float],
    polygon: list[tuple[float, float]],
    max_size: int,
    fill: Color,
    min_size: int = 8,
    stroke: int = 0,
) -> None:
    left = max(0, math.floor(min(x for x, _ in polygon)))
    top = max(0, math.floor(min(y for _, y in polygon)))
    right = min(image.width, math.ceil(max(x for x, _ in polygon)) + 1)
    bottom = min(image.height, math.ceil(max(y for _, y in polygon)) + 1)
    if right <= left or bottom <= top:
        return
    mask = Image.new("L", (right - left, bottom - top), 0)
    safe_polygon = [
        (
            center[0] + (x - center[0]) * 0.88 - left,
            center[1] + (y - center[1]) * 0.88 - top,
        )
        for x, y in polygon
    ]
    ImageDraw.Draw(mask).polygon(safe_polygon, fill=255)
    for size in range(max_size, min_size - 1, -2):
        font = _font(size)
        text_mask = Image.new("L", mask.size, 0)
        text_draw = ImageDraw.Draw(text_mask)
        box = text_draw.textbbox((0, 0), label, font=font, stroke_width=stroke)
        x = center[0] - left - (box[2] - box[0]) / 2 - box[0]
        y = center[1] - top - (box[3] - box[1]) / 2 - box[1]
        text_draw.text((x, y), label, font=font, fill=255, stroke_width=stroke)
        if text_mask.getbbox() and not ImageChops.subtract(text_mask, mask).getbbox():
            ImageDraw.Draw(image).text(
                (x + left, y + top),
                label,
                font=font,
                fill=fill,
                stroke_width=stroke,
                stroke_fill=_shade(fill, 0.7),
            )
            return


def _normalize(vector: Point) -> Point:
    length = math.sqrt(sum(value * value for value in vector))
    if length == 0:
        raise ValueError("Cannot normalize a zero-length vector")
    return tuple(value / length for value in vector)  # type: ignore[return-value]


def _sub(a: Point, b: Point) -> Point:
    return tuple(a[index] - b[index] for index in range(3))  # type: ignore[return-value]


def _scale(point: Point, amount: float) -> Point:
    return tuple(value * amount for value in point)  # type: ignore[return-value]


def _dot(a: Point, b: Point) -> float:
    return sum(a[index] * b[index] for index in range(3))


def _cross(a: Point, b: Point) -> Point:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _center(points: Iterable[Point]) -> Point:
    points = tuple(points)
    return tuple(
        sum(point[index] for point in points) / len(points) for index in range(3)
    )  # type: ignore[return-value]


def _orient_faces(
    vertices: tuple[Point, ...], faces: Iterable[Face]
) -> tuple[Face, ...]:
    oriented = []
    for face in faces:
        center = _center(vertices[index] for index in face)
        normal = _cross(
            _sub(vertices[face[1]], vertices[face[0]]),
            _sub(vertices[face[2]], vertices[face[0]]),
        )
        normal = _normalize(normal)
        if _dot(normal, center) < 0:
            normal = _scale(normal, -1)
        up_candidate = (0.0, 0.0, 1.0)
        if abs(_dot(normal, up_candidate)) > 0.95:
            up_candidate = (0.0, 1.0, 0.0)
        right = _normalize(_cross(up_candidate, normal))
        up = _cross(normal, right)
        ordered = tuple(
            sorted(
                face,
                key=lambda index: math.atan2(
                    _dot(_sub(vertices[index], center), up),
                    _dot(_sub(vertices[index], center), right),
                ),
            )
        )
        oriented.append(ordered)
    return tuple(oriented)


def _tetrahedron() -> tuple[tuple[Point, ...], tuple[Face, ...]]:
    vertices = ((1, 1, 1), (-1, -1, 1), (-1, 1, -1), (1, -1, -1))
    faces = tuple(itertools.combinations(range(4), 3))
    return vertices, _orient_faces(vertices, faces)


def _cube() -> tuple[tuple[Point, ...], tuple[Face, ...]]:
    vertices = tuple((x, y, z) for z in (-1, 1) for y in (-1, 1) for x in (-1, 1))
    faces = []
    for axis in range(3):
        for side in (-1, 1):
            face = tuple(
                index for index, vertex in enumerate(vertices) if vertex[axis] == side
            )
            faces.append(face)
    return vertices, _orient_faces(vertices, faces)


def _octahedron() -> tuple[tuple[Point, ...], tuple[Face, ...]]:
    vertices = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
    faces = []
    for x, y, z in itertools.product((-1, 1), repeat=3):
        faces.append(
            tuple((0 if x == 1 else 1, 2 if y == 1 else 3, 4 if z == 1 else 5))
        )
    return vertices, _orient_faces(vertices, faces)


def _icosahedron() -> tuple[tuple[Point, ...], tuple[Face, ...]]:
    phi = (1 + math.sqrt(5)) / 2
    vertices = (
        tuple((0, sy, sz * phi) for sy, sz in itertools.product((-1, 1), repeat=2))
        + tuple((sx, sy * phi, 0) for sx, sy in itertools.product((-1, 1), repeat=2))
        + tuple((sx * phi, 0, sz) for sx, sz in itertools.product((-1, 1), repeat=2))
    )
    faces: list[Face] = []
    for triple in itertools.combinations(range(len(vertices)), 3):
        a, b, c = (vertices[index] for index in triple)
        normal = _cross(_sub(b, a), _sub(c, a))
        sides = [_dot(normal, _sub(point, a)) for point in vertices]
        if all(side <= 1e-8 for side in sides) or all(side >= -1e-8 for side in sides):
            faces.append(triple)
    return vertices, _orient_faces(vertices, faces)


def _dodecahedron() -> tuple[tuple[Point, ...], tuple[Face, ...]]:
    """Build the dodecahedral dual of the icosahedron for a twelve-sided die."""
    ico_vertices, ico_faces = _icosahedron()
    vertices = tuple(
        _center(ico_vertices[index] for index in face) for face in ico_faces
    )
    faces = tuple(
        tuple(index for index, face in enumerate(ico_faces) if vertex in face)
        for vertex in range(len(ico_vertices))
    )
    return vertices, _orient_faces(vertices, faces)


def _trapezohedron(sides: int = 5) -> tuple[tuple[Point, ...], tuple[Face, ...]]:
    apex_height = 1.15
    ring_height = (
        apex_height * (1 - math.cos(math.pi / sides)) / (1 + math.cos(math.pi / sides))
    )
    vertices: list[Point] = [(0, 0, apex_height), (0, 0, -apex_height)]
    for z, offset in ((ring_height, 0), (-ring_height, math.pi / sides)):
        vertices.extend(
            (
                math.cos(2 * math.pi * index / sides + offset),
                math.sin(2 * math.pi * index / sides + offset),
                z,
            )
            for index in range(sides)
        )
    top_ring = tuple(range(2, 2 + sides))
    bottom_ring = tuple(range(2 + sides, 2 + 2 * sides))
    faces = []
    for index in range(sides):
        next_index = (index + 1) % sides
        faces.append((0, top_ring[index], bottom_ring[index], top_ring[next_index]))
        faces.append(
            (1, bottom_ring[index], top_ring[next_index], bottom_ring[next_index])
        )
    return tuple(vertices), _orient_faces(tuple(vertices), faces)


def _face_basis(vertices: tuple[Point, ...], face: Face) -> tuple[Point, Point, Point]:
    center = _center(vertices[index] for index in face)
    normal = _normalize(
        _cross(
            _sub(vertices[face[1]], vertices[face[0]]),
            _sub(vertices[face[2]], vertices[face[0]]),
        )
    )
    up_candidate = (0.0, 0.0, 1.0)
    projected_up = _sub(up_candidate, _scale(normal, _dot(up_candidate, normal)))
    if math.sqrt(_dot(projected_up, projected_up)) < 0.2:
        up_candidate = (0.0, 1.0, 0.0)
        projected_up = _sub(up_candidate, _scale(normal, _dot(up_candidate, normal)))
    up = _normalize(projected_up)
    right = _normalize(_cross(up, normal))
    return center, right, up


def _face_uvs(
    vertices: tuple[Point, ...], face: Face, tile_x: int, tile_y: int, atlas_height: int
) -> tuple[tuple[float, float], ...]:
    center, right, up = _face_basis(vertices, face)
    projections = [
        (
            _dot(_sub(vertices[index], center), right),
            _dot(_sub(vertices[index], center), up),
        )
        for index in face
    ]
    extent = max(max(abs(x), abs(y)) for x, y in projections) or 1
    result = []
    for x, y in projections:
        u = (tile_x + TILE_SIZE * (0.5 + x / extent * 0.39)) / (
            ATLAS_COLUMNS * TILE_SIZE
        )
        image_v = (tile_y + TILE_SIZE * (0.5 - y / extent * 0.39)) / atlas_height
        result.append((u, 1 - image_v))
    return tuple(result)


def _pip_positions(value: int) -> tuple[tuple[float, float], ...]:
    patterns = {
        1: ((0, 0),),
        2: ((-0.42, -0.42), (0.42, 0.42)),
        3: ((-0.42, -0.42), (0, 0), (0.42, 0.42)),
        4: ((-0.42, -0.42), (0.42, -0.42), (-0.42, 0.42), (0.42, 0.42)),
        5: ((-0.42, -0.42), (0.42, -0.42), (0, 0), (-0.42, 0.42), (0.42, 0.42)),
        6: (
            (-0.42, -0.42),
            (0.42, -0.42),
            (-0.42, 0),
            (0.42, 0),
            (-0.42, 0.42),
            (0.42, 0.42),
        ),
    }
    return patterns[value]


def _make_face_atlas(
    path: Path,
    vertices: tuple[Point, ...],
    faces: tuple[Face, ...],
    labels: tuple[str, ...],
    body: Color,
    mark: Color,
    edge: Color,
    pips: bool = False,
) -> None:
    rows = math.ceil(len(faces) / ATLAS_COLUMNS)
    atlas_height = rows * TILE_SIZE
    atlas = Image.new("RGB", (ATLAS_COLUMNS * TILE_SIZE, atlas_height), body)
    draw = ImageDraw.Draw(atlas)
    light = _normalize((-0.45, -0.55, 0.9))
    for index, (face, label) in enumerate(zip(faces, labels, strict=True)):
        column, row = index % ATLAS_COLUMNS, index // ATLAS_COLUMNS
        tile_x, tile_y = column * TILE_SIZE, row * TILE_SIZE
        center, right, up = _face_basis(vertices, face)
        projections = [
            (
                _dot(_sub(vertices[vertex], center), right),
                _dot(_sub(vertices[vertex], center), up),
            )
            for vertex in face
        ]
        extent = max(max(abs(x), abs(y)) for x, y in projections) or 1
        inset = 0.11
        shape = [
            (
                tile_x + TILE_SIZE * (0.5 + x / extent * (0.5 - inset)),
                tile_y + TILE_SIZE * (0.5 - y / extent * (0.5 - inset)),
            )
            for x, y in projections
        ]
        normal = _normalize(
            _cross(
                _sub(vertices[face[1]], vertices[face[0]]),
                _sub(vertices[face[2]], vertices[face[0]]),
            )
        )
        illumination = 0.8 + 0.45 * max(0, _dot(normal, light))
        draw.polygon(shape, fill=_shade(body, illumination))
        draw.line(shape + [shape[0]], fill=edge, width=5, joint="curve")
        inner = [
            (
                tile_x + TILE_SIZE * (0.5 + x / extent * (0.5 - inset - 0.035)),
                tile_y + TILE_SIZE * (0.5 - y / extent * (0.5 - inset - 0.035)),
            )
            for x, y in projections
        ]
        draw.line(inner + [inner[0]], fill=_shade(body, 1.4), width=2, joint="curve")
        if pips:
            radius = TILE_SIZE * 0.034
            for dx, dy in _pip_positions(int(label)):
                px = tile_x + TILE_SIZE * (0.5 + dx * 0.52)
                py = tile_y + TILE_SIZE * (0.5 + dy * 0.52)
                draw.ellipse(
                    (px - radius, py - radius, px + radius, py + radius),
                    fill=mark,
                    outline=_shade(mark, 0.72),
                    width=2,
                )
        else:
            size = 94 if len(label) == 1 else 78
            _draw_fitted_text(
                atlas,
                label,
                (tile_x + TILE_SIZE / 2, tile_y + TILE_SIZE / 2),
                shape,
                size,
                mark,
                stroke=1,
            )
    path.parent.mkdir(parents=True, exist_ok=True)
    atlas.save(path)


def _egg_text(
    name: str,
    vertices: tuple[Point, ...],
    faces: tuple[Face, ...],
    face_texture: str,
) -> str:
    lines = ["<CoordinateSystem> { Z-up }", f"<Group> {name} {{"]
    lines.extend(
        (
            "  <Texture> faces {",
            f'    "{face_texture}"',
            "    <Scalar> wrap { clamp }",
            "  }",
        )
    )
    atlas_height = math.ceil(len(faces) / ATLAS_COLUMNS) * TILE_SIZE
    for face_index, face in enumerate(faces):
        normal = _normalize(
            _cross(
                _sub(vertices[face[1]], vertices[face[0]]),
                _sub(vertices[face[2]], vertices[face[0]]),
            )
        )
        pool = f"f{face_index}"
        lines.append(f"  <VertexPool> {pool} {{")
        tile_x = (face_index % ATLAS_COLUMNS) * TILE_SIZE
        tile_y = (face_index // ATLAS_COLUMNS) * TILE_SIZE
        uvs = _face_uvs(vertices, face, tile_x, tile_y, atlas_height)
        for vertex_index, index in enumerate(face):
            point = vertices[index]
            uv = uvs[vertex_index]
            lines.append(
                f"    <Vertex> {vertex_index} {{ {point[0]:.6f} {point[1]:.6f} "
                f"{point[2]:.6f} <Normal> {{ {normal[0]:.6f} {normal[1]:.6f} "
                f"{normal[2]:.6f} }} <RGBA> {{ 1 1 1 1 }} "
                f"<UV> {{ {uv[0]:.6f} {uv[1]:.6f} }} }}"
            )
        lines.append("  }")
        indices = " ".join(str(index) for index in range(len(face)))
        lines.append(
            f"  <Polygon> {{\n    <TRef> {{ faces }}\n    <VertexRef> {{ {indices} "
            f"<Ref> {{ {pool} }} }}\n  }}"
        )
    lines.append("}")
    return "\n".join(lines) + "\n"


def _write_model(path: Path, *args, **kwargs) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_egg_text(*args, **kwargs), encoding="utf-8")


def _project(
    point: Point, right: Point, up: Point, scale: float, center: tuple[float, float]
) -> tuple[float, float]:
    return center[0] + _dot(point, right) * scale, center[1] - _dot(point, up) * scale


def _draw_die_icon(
    path: Path | None,
    vertices: tuple[Point, ...],
    faces: tuple[Face, ...],
    labels: tuple[str, ...],
    body: Color,
    mark: Color,
    edge: Color,
    pips: bool = False,
    size: int = ICON_SIZE,
    view: Point | None = None,
) -> Image.Image:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    view = _normalize(view or (3.2, -4.4, 3.3))
    global_up = (0.0, 0.0, 1.0)
    right_vector = _cross(global_up, view)
    if _dot(right_vector, right_vector) < 1e-8:
        global_up = (0.0, 1.0, 0.0)
        right_vector = _cross(global_up, view)
    right = _normalize(right_vector)
    up = _normalize(_cross(view, right))
    visible = []
    for face_index, face in enumerate(faces):
        normal = _normalize(
            _cross(
                _sub(vertices[face[1]], vertices[face[0]]),
                _sub(vertices[face[2]], vertices[face[0]]),
            )
        )
        depth = _dot(_center(vertices[index] for index in face), view)
        if _dot(normal, view) > 0.035:
            visible.append((depth, face_index, face, normal))
    visible.sort(key=lambda item: item[0])
    projected = [(_dot(point, right), _dot(point, up)) for point in vertices]
    min_x = min(point[0] for point in projected)
    max_x = max(point[0] for point in projected)
    min_y = min(point[1] for point in projected)
    max_y = max(point[1] for point in projected)
    scale = min(size * 0.76 / (max_x - min_x), size * 0.76 / (max_y - min_y))
    middle = (
        size / 2 - (min_x + max_x) / 2 * scale,
        size / 2 + (min_y + max_y) / 2 * scale,
    )
    light = _normalize((-0.45, -0.55, 0.9))
    for _, face_index, face, normal in visible:
        points = [_project(vertices[index], right, up, scale, middle) for index in face]
        illumination = 0.77 + 0.36 * max(0, _dot(normal, light))
        face_color = _shade(body, illumination)
        draw.polygon(points, fill=face_color, outline=edge)
        draw.line(
            points + [points[0]],
            fill=_shade(edge, 0.86),
            width=max(2, size // 180),
            joint="curve",
        )
        cx = sum(point[0] for point in points) / len(points)
        cy = sum(point[1] for point in points) / len(points)
        width = max(point[0] for point in points) - min(point[0] for point in points)
        height = max(point[1] for point in points) - min(point[1] for point in points)
        if pips:
            radius = max(3, min(width, height) * 0.055)
            for dx, dy in _pip_positions(int(labels[face_index])):
                px = cx + dx * width * 0.30
                py = cy + dy * height * 0.30
                draw.ellipse(
                    (px - radius, py - radius, px + radius, py + radius), fill=mark
                )
        else:
            font_size = int(
                min(width, height) * (0.43 if len(labels[face_index]) == 1 else 0.34)
            )
            _draw_fitted_text(
                image,
                labels[face_index],
                (cx, cy),
                points,
                max(14, font_size),
                mark,
                min_size=14,
            )
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        image.save(path)
    return image


def _roll_view(vertices: tuple[Point, ...], face: Face) -> Point:
    return _normalize(
        _cross(
            _sub(vertices[face[1]], vertices[face[0]]),
            _sub(vertices[face[2]], vertices[face[0]]),
        )
    )


def _make_roll_face_atlas(
    path: Path,
    vertices: tuple[Point, ...],
    faces: tuple[Face, ...],
    labels: tuple[str, ...],
    body: Color,
    mark: Color,
    edge: Color,
    pips: bool = False,
) -> None:
    rows = math.ceil(len(faces) / ATLAS_COLUMNS)
    atlas = Image.new(
        "RGBA", (ATLAS_COLUMNS * TILE_SIZE, rows * TILE_SIZE), (0, 0, 0, 0)
    )
    for index, face in enumerate(faces):
        view = _roll_view(vertices, face)
        tile = _draw_die_icon(
            None,
            vertices,
            faces,
            labels,
            body,
            mark,
            edge,
            pips,
            size=TILE_SIZE,
            view=view,
        )
        atlas.alpha_composite(
            tile,
            (
                index % ATLAS_COLUMNS * TILE_SIZE,
                index // ATLAS_COLUMNS * TILE_SIZE,
            ),
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    atlas.save(path)


def _draw_coin_face(path: Path, side: str, metal: Color) -> Image.Image:
    source_name = {
        "heads": "washington_quarter_obverse.jpg",
        "tails": "washington_quarter_reverse.jpg",
    }[side]
    with Image.open(COIN_SOURCE_DIR / source_name) as source:
        relief = ImageOps.grayscale(source.convert("RGB")).resize(
            (COIN_FACE_DIAMETER, COIN_FACE_DIAMETER), Image.Resampling.LANCZOS
        )
    relief = ImageOps.autocontrast(relief, cutoff=0.5)
    tinted = ImageOps.colorize(
        relief,
        black=_shade(metal, 0.22),
        mid=metal,
        white=_shade(metal, 1.34),
        midpoint=128,
    ).convert("RGBA")
    mask = Image.new("L", relief.size, 0)
    ImageDraw.Draw(mask).ellipse(
        (0, 0, COIN_FACE_DIAMETER - 1, COIN_FACE_DIAMETER - 1), fill=255
    )
    tinted.putalpha(mask)
    image = Image.new("RGBA", (COIN_TEXTURE_SIZE, COIN_TEXTURE_SIZE), (0, 0, 0, 0))
    image.alpha_composite(tinted, (COIN_FACE_MARGIN, COIN_FACE_MARGIN))
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)
    return image


def _make_coin_model(path: Path, metal: Color) -> None:
    segments = 48
    radius = 1.0
    half_thickness = 0.075
    vertices: list[Point] = []
    for z in (-half_thickness, half_thickness):
        vertices.extend(
            (
                radius * math.cos(2 * math.pi * index / segments),
                radius * math.sin(2 * math.pi * index / segments),
                z,
            )
            for index in range(segments)
        )
    faces: list[Face] = []
    faces.append(tuple(range(segments)))
    faces.append(tuple(range(segments, segments * 2)))
    for index in range(segments):
        following = (index + 1) % segments
        faces.append((index, following, segments + following, segments + index))
    oriented = _orient_faces(tuple(vertices), faces)
    lines = ["<CoordinateSystem> { Z-up }", "<Group> coinflip {"]
    for texture_name, texture_file in (
        ("heads", "coin_heads.png"),
        ("tails", "coin_tails.png"),
    ):
        lines.extend(
            (
                f"  <Texture> {texture_name} {{",
                f'    "../../textures/drama_dice/{texture_file}"',
                "    <Scalar> wrap { clamp }",
                "  }",
            )
        )
    for face_index, face in enumerate(oriented):
        normal = _normalize(
            _cross(
                _sub(vertices[face[1]], vertices[face[0]]),
                _sub(vertices[face[2]], vertices[face[0]]),
            )
        )
        pool = f"coin{face_index}"
        lines.append(f"  <VertexPool> {pool} {{")
        for local_index, index in enumerate(face):
            point = vertices[index]
            uv_text = ""
            if face_index < 2:
                u = 0.5 + point[0] * (0.459 if face_index == 1 else -0.459)
                v = 0.5 + point[1] * 0.459
                uv_text = f" <UV> {{ {u:.6f} {v:.6f} }}"
            color = (255, 255, 255) if face_index < 2 else metal
            lines.append(
                f"    <Vertex> {local_index} {{ {point[0]:.6f} {point[1]:.6f} "
                f"{point[2]:.6f} <Normal> {{ {normal[0]:.6f} {normal[1]:.6f} "
                f"{normal[2]:.6f} }} <RGBA> {{ {color[0] / 255:.5f} "
                f"{color[1] / 255:.5f} {color[2] / 255:.5f} 1 }}{uv_text} }}"
            )
        lines.append("  }")
        indices = " ".join(str(index) for index in range(len(face)))
        ref = (
            f"    <TRef> {{ {'tails' if face_index == 0 else 'heads'} }}\n"
            if face_index < 2
            else ""
        )
        lines.append(
            f"  <Polygon> {{\n{ref}    <VertexRef> {{ {indices} "
            f"<Ref> {{ {pool} }} }}\n  }}"
        )
    lines.append("}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _make_coin_icon(heads_path: Path, tails_path: Path, output_path: Path) -> None:
    size = ICON_SIZE
    composition = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    for source_path, x, angle in ((tails_path, 70, -11), (heads_path, 220, 9)):
        face = (
            Image.open(source_path)
            .convert("RGBA")
            .resize((252, 252), Image.Resampling.LANCZOS)
        )
        face = face.resize((252, 218), Image.Resampling.LANCZOS).rotate(
            angle, resample=Image.Resampling.BICUBIC, expand=True
        )
        shadow = Image.new("RGBA", face.size, (25, 16, 8, 0))
        shadow.putalpha(face.getchannel("A").point(lambda value: int(value * 0.25)))
        composition.alpha_composite(shadow, (x + 4, 163 + 8))
        composition.alpha_composite(face, (x, 163))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    composition.save(output_path)


def generate_assets(
    root: Path = ROOT,
    body_color: str = DEFAULT_BODY,
    mark_color: str = DEFAULT_MARK,
    edge_color: str = DEFAULT_EDGE,
    metal_color: str = DEFAULT_METAL,
    missing_only: bool = False,
) -> dict[str, Path]:
    """Generate dice assets under root, optionally leaving existing files untouched."""
    body, mark, edge, metal = map(
        _rgb, (body_color, mark_color, edge_color, metal_color)
    )
    texture_dir = root / TEXTURE_DIR
    model_dir = root / MODEL_DIR
    texture_dir.mkdir(parents=True, exist_ok=True)
    model_dir.mkdir(parents=True, exist_ok=True)
    generated: dict[str, Path] = {}

    def should_generate(path: Path) -> bool:
        return not missing_only or not path.exists()

    dice = {
        "d4": (*_tetrahedron(), tuple(str(value) for value in range(1, 5)), False),
        "d6": (*_cube(), ("1", "6", "2", "5", "3", "4"), True),
        "d8": (*_octahedron(), tuple(str(value) for value in range(1, 9)), False),
        "d10": (*_trapezohedron(), tuple(str(value) for value in range(1, 11)), False),
        "d12": (*_dodecahedron(), tuple(str(value) for value in range(1, 13)), False),
        "d10_percentile_tens": (
            *_trapezohedron(),
            tuple(f"{value:02}" for value in range(0, 100, 10)),
            False,
        ),
        "d20": (*_icosahedron(), tuple(str(value) for value in range(1, 21)), False),
    }
    for name, (vertices, faces, labels, pips) in dice.items():
        image_path = texture_dir / f"{name}_faces.png"
        if should_generate(image_path):
            _make_face_atlas(
                image_path, vertices, faces, labels, body, mark, edge, pips
            )
        model_path = model_dir / f"{name}.egg"
        if should_generate(model_path):
            _write_model(
                model_path,
                name,
                vertices,
                faces,
                f"../../textures/drama_dice/{name}_faces.png",
            )
        icon_path = texture_dir / f"{name}.png"
        if should_generate(icon_path):
            _draw_die_icon(icon_path, vertices, faces, labels, body, mark, edge, pips)
        roll_faces_path = texture_dir / f"{name}_roll_faces.png"
        if should_generate(roll_faces_path):
            _make_roll_face_atlas(
                roll_faces_path,
                vertices,
                faces,
                labels,
                body,
                mark,
                edge,
                pips,
            )
        generated[name] = model_path
        generated[f"{name}_icon"] = icon_path
        generated[f"{name}_faces"] = image_path
        generated[f"{name}_roll_faces"] = roll_faces_path

    heads = texture_dir / "coin_heads.png"
    tails = texture_dir / "coin_tails.png"
    if should_generate(heads):
        _draw_coin_face(heads, "heads", metal)
    if should_generate(tails):
        _draw_coin_face(tails, "tails", metal)
    coin_model = model_dir / "coinflip.egg"
    if should_generate(coin_model):
        _make_coin_model(coin_model, metal)
    coin_icon = texture_dir / "coinflip.png"
    if should_generate(coin_icon):
        _make_coin_icon(heads, tails, coin_icon)
    generated.update(
        coinflip=coin_model, coinflip_icon=coin_icon, coin_heads=heads, coin_tails=tails
    )

    percentile_icon = texture_dir / "percentile.png"
    if should_generate(percentile_icon):
        percentile = Image.new("RGBA", (ICON_SIZE, ICON_SIZE), (0, 0, 0, 0))
        for name, x in (("d10_percentile_tens", 10), ("d10", 262)):
            die = Image.open(texture_dir / f"{name}.png").convert("RGBA")
            die = die.resize((240, 240), Image.Resampling.LANCZOS)
            percentile.alpha_composite(die, (x, 110))
        percentile.save(percentile_icon)
    generated["percentile_icon"] = percentile_icon

    return generated


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-root",
        type=Path,
        default=ROOT,
        help="project root in which to write assets",
    )
    parser.add_argument(
        "--body-color", default=DEFAULT_BODY, help="six-digit hex dice body color"
    )
    parser.add_argument(
        "--mark-color", default=DEFAULT_MARK, help="six-digit hex number and pip color"
    )
    parser.add_argument(
        "--edge-color",
        default=DEFAULT_EDGE,
        help="six-digit hex bevel and outline color",
    )
    parser.add_argument(
        "--metal-color", default=DEFAULT_METAL, help="six-digit hex quarter tint color"
    )
    parser.add_argument(
        "--missing-only",
        action="store_true",
        help="create missing assets without replacing existing files",
    )
    return parser


def main() -> None:
    args = _parser().parse_args()
    generated = generate_assets(
        args.output_root,
        args.body_color,
        args.mark_color,
        args.edge_color,
        args.metal_color,
        args.missing_only,
    )
    print(f"Generated {len(generated)} drama-dice assets under {args.output_root}")


if __name__ == "__main__":
    main()
