import math
import random
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter
from panda3d.core import Filename


TEXTURE_SIZE = 512


def make_normal_map(path):
    """Derive a tileable tangent-space normal map from a stone texture."""
    with Image.open(Filename(str(path)).toOsSpecific()) as source:
        height = source.convert("L").filter(ImageFilter.GaussianBlur(1))
    left = ImageChops.offset(height, 1, 0).tobytes()
    right = ImageChops.offset(height, -1, 0).tobytes()
    above = ImageChops.offset(height, 0, 1).tobytes()
    below = ImageChops.offset(height, 0, -1).tobytes()
    pixels = bytearray()
    for l, r, a, b in zip(left, right, above, below):
        x, y = (l - r) / 32, (b - a) / 32
        length = math.sqrt(x * x + y * y + 1)
        pixels.extend((round(128 + 127 * x / length),
                       round(128 + 127 * y / length), round(128 + 127 / length)))
    return Image.frombytes("RGB", height.size, bytes(pixels))


def _draw_wrapped_polygon(draw, points, fill):
    for offset_x in (-TEXTURE_SIZE, 0, TEXTURE_SIZE):
        for offset_y in (-TEXTURE_SIZE, 0, TEXTURE_SIZE):
            draw.polygon(
                [(x + offset_x, y + offset_y) for x, y in points],
                fill=fill,
            )


def _draw_brick(draw, x, y, seed):
    rng = random.Random(seed)
    width, height = 128, 64
    inset = 4
    points = [
        (x + inset, y + inset + rng.randint(-1, 1)),
        (x + width - inset, y + inset + rng.randint(-1, 1)),
        (x + width - inset + rng.randint(-1, 1), y + height // 2),
        (x + width - inset, y + height - inset + rng.randint(-1, 1)),
        (x + inset, y + height - inset + rng.randint(-1, 1)),
        (x + inset + rng.randint(-1, 1), y + height // 2),
    ]
    shade = rng.randint(112, 151)
    _draw_wrapped_polygon(draw, points, fill=(shade, shade, shade))

    highlight = shade + 12
    _draw_wrapped_polygon(
        draw,
        [points[0], points[1], (points[1][0] - 3, points[1][1] + 4),
         (points[0][0] + 3, points[0][1] + 4)],
        fill=(highlight, highlight, highlight),
    )
    shadow = shade - 13
    _draw_wrapped_polygon(
        draw,
        [points[3], points[4], (points[4][0] + 2, points[4][1] - 4),
         (points[3][0] - 2, points[3][1] - 4)],
        fill=(shadow, shadow, shadow),
    )

    for _ in range(3):
        fleck_x = rng.randint(x + 16, x + width - 16)
        fleck_y = rng.randint(y + 14, y + height - 14)
        fleck_shade = max(0, min(255, shade + rng.randint(-18, 18)))
        _draw_wrapped_polygon(
            draw,
            [(fleck_x, fleck_y), (fleck_x + 3, fleck_y + 1),
             (fleck_x + 2, fleck_y + 3)],
            fill=(fleck_shade, fleck_shade, fleck_shade),
        )


def make_gray_brick(filename, seed=0):
    image = Image.new("RGB", (TEXTURE_SIZE, TEXTURE_SIZE), (82, 82, 82))
    draw = ImageDraw.Draw(image)

    for row in range(-1, 9):
        row_key = row % 8
        offset = 64 if row_key % 2 else 0
        for column in range(-2, 6):
            column_key = column % 4
            brick_seed = seed * 1000 + row_key * 4 + column_key
            _draw_brick(draw, column * 128 + offset, row * 64, brick_seed)

    draw.rectangle((0, 0, TEXTURE_SIZE - 1, TEXTURE_SIZE - 1), outline=(82, 82, 82))
    image.save(filename)


def ensure_exit_doorway(brick_path):
    """Draw a doorway on a two-tile wall using its actual brick texture."""
    brick_path = Path(Filename(str(brick_path)).toOsSpecific())
    directory = brick_path.parent
    path = directory / "room_exit_doorway.png"
    if not path.exists():
        with Image.open(brick_path) as source:
            brick = source.convert("RGB")
        directory.mkdir(parents=True, exist_ok=True)
        size = brick.width
        image = Image.new("RGB", (size * 2, brick.height))
        image.paste(brick, (0, 0))
        image.paste(brick, (size, 0))
        draw = ImageDraw.Draw(image)
        # A rounded stone surround and a dark opening, flush with the floor.
        draw.ellipse((size * .24, size * .12, size * .76, size * .64),
                     fill=(76, 76, 76))
        draw.rectangle((size * .24, size * .38, size * .76, size), fill=(76, 76, 76))
        draw.ellipse((size * .29, size * .17, size * .71, size * .59),
                     fill=(22, 23, 25))
        draw.rectangle((size * .29, size * .38, size * .71, size), fill=(22, 23, 25))
        draw.line((size * .29, size * .96, size * .71, size * .96),
                  fill=(45, 45, 45), width=4)
        image.save(path)
    return path


def _draw_cobble(draw, x, y, seed):
    rng = random.Random(seed)
    size = 64
    left = x + rng.randint(3, 6)
    right = x + size - rng.randint(3, 6)
    top = y + rng.randint(3, 6)
    bottom = y + size - rng.randint(3, 6)
    points = [
        (left + rng.randint(8, 15), top),
        (right - rng.randint(8, 15), top + rng.randint(-2, 2)),
        (right, top + rng.randint(8, 15)),
        (right + rng.randint(-2, 2), bottom - rng.randint(8, 15)),
        (right - rng.randint(8, 15), bottom),
        (left + rng.randint(8, 15), bottom + rng.randint(-2, 2)),
        (left, bottom - rng.randint(8, 15)),
        (left + rng.randint(-2, 2), top + rng.randint(8, 15)),
    ]
    shade = rng.randint(57, 91)
    _draw_wrapped_polygon(draw, points, fill=(shade, shade, shade))

    highlight = min(255, shade + 12)
    _draw_wrapped_polygon(
        draw,
        [points[0], points[1], points[2],
         (points[2][0] - 4, points[2][1] - 5),
         (points[1][0] - 4, points[1][1] + 4),
         (points[0][0] + 3, points[0][1] + 4)],
        fill=(highlight, highlight, highlight),
    )


def make_cobblestone_road(filename, seed=0):
    image = Image.new("RGB", (TEXTURE_SIZE, TEXTURE_SIZE), (38, 38, 38))
    draw = ImageDraw.Draw(image)

    for row in range(-1, 9):
        row_key = row % 8
        offset = 32 if row_key % 2 else 0
        for column in range(-2, 10):
            column_key = column % 8
            cobble_seed = seed * 1000 + row_key * 8 + column_key
            _draw_cobble(draw, column * 64 + offset, row * 64, cobble_seed)

    draw.rectangle((0, 0, TEXTURE_SIZE - 1, TEXTURE_SIZE - 1), outline=(38, 38, 38))
    image.save(filename)


def ensure_textures(assets_dir=None, variants=2):
    """Create missing tiling world textures and return their paths by material."""
    if variants < 1:
        raise ValueError("variants must be positive")
    directory = (Path(assets_dir) if assets_dir is not None
                 else Path(__file__).resolve().parents[2] / "assets" / "textures")
    directory.mkdir(parents=True, exist_ok=True)
    materials = {
        "gray_brick": make_gray_brick,
        "cobblestone_road": make_cobblestone_road,
    }
    result = {}
    for name, generate in materials.items():
        paths = [directory / f"{name}_{index}.png" for index in range(1, variants + 1)]
        for index, path in enumerate(paths):
            if not path.exists():
                generate(path, seed=index)
        result[name] = paths
    return result


if __name__ == "__main__":
    ensure_textures()