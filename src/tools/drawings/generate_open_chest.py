"""Draw the opened-chest interior used as the item-management backdrop."""

from pathlib import Path
import random

from PIL import Image, ImageDraw, ImageFilter


CHEST_SIZE = (1280, 908)
WOOD_DARK = (78, 48, 26)
WOOD_MID = (122, 78, 40)
WOOD_LIGHT = (164, 112, 62)
WOOD_HIGHLIGHT = (196, 146, 86)
LINING = (226, 210, 176)
LINING_SHADOW = (196, 176, 138)
IRON = (78, 76, 74)
IRON_LIGHT = (148, 146, 140)
IRON_DARK = (42, 40, 38)
RIVET = (186, 178, 158)


def _wood_fill(draw, box, base, rng, grain=18):
    """Fill a rectangle with plank seams and short grain strokes."""
    left, top, right, bottom = box
    draw.rectangle(box, fill=base)
    plank = 46
    y = top
    shade = 0
    while y < bottom:
        next_y = min(bottom, y + plank)
        tone = tuple(max(0, min(255, channel + shade)) for channel in base)
        draw.rectangle((left, y, right, next_y), fill=tone)
        draw.line((left, y, right, y), fill=tuple(max(0, c - 22) for c in tone))
        shade = 8 if shade == 0 else 0
        y = next_y
    for _ in range(grain * max(1, (right - left) // 80)):
        x = rng.randint(left + 4, max(left + 5, right - 8))
        y = rng.randint(top + 3, max(top + 4, bottom - 6))
        length = rng.randint(18, 70)
        wobble = rng.randint(-3, 3)
        color = tuple(max(0, min(255, channel + rng.randint(-18, 14))) for channel in base)
        draw.line((x, y, min(right - 2, x + length), y + wobble), fill=color, width=1)


def _rivets(draw, points):
    for x, y in points:
        draw.ellipse((x - 4, y - 4, x + 4, y + 4), fill=IRON_DARK)
        draw.ellipse((x - 3, y - 3, x + 3, y + 3), fill=RIVET)
        draw.point((x - 1, y - 1), fill=(230, 224, 206))


def _iron_strap(draw, box, vertical=False):
    draw.rectangle(box, fill=IRON)
    left, top, right, bottom = box
    draw.line((left, top, right, top), fill=IRON_LIGHT)
    draw.line((left, bottom, right, bottom), fill=IRON_DARK)
    if vertical:
        mid = (left + right) // 2
        _rivets(draw, [(mid, top + 16), (mid, (top + bottom) // 2), (mid, bottom - 16)])
    else:
        mid = (top + bottom) // 2
        _rivets(draw, [(left + 18, mid), ((left + right) // 2, mid), (right - 18, mid)])


def make_open_chest(filename, size=CHEST_SIZE):
    """Paint an opened wooden chest whose pale lining keeps UI text readable."""
    width, height = size
    rng = random.Random(19)
    image = Image.new("RGB", size, (86, 56, 32))
    draw = ImageDraw.Draw(image)

    # Table-like surround so the chest sits in the same wood family as the UI.
    _wood_fill(draw, (0, 0, width, height), (96, 64, 36), rng, grain=10)

    lid = (70, 28, width - 70, 188)
    body = (48, 176, width - 48, height - 28)
    cavity = (92, 214, width - 92, height - 78)
    lining = (112, 232, width - 112, height - 96)

    # Open lid, hinged along its lower edge, showing the pale inner face.
    _wood_fill(draw, lid, WOOD_MID, rng, grain=14)
    lid_inner = (lid[0] + 18, lid[1] + 16, lid[2] - 18, lid[3] - 14)
    draw.rectangle(lid_inner, fill=(168, 138, 92))
    _wood_fill(draw, lid_inner, (176, 146, 98), rng, grain=8)
    draw.rectangle(lid, outline=WOOD_DARK, width=4)
    _iron_strap(draw, (lid[0] + 36, lid[1] + 8, lid[0] + 62, lid[3] - 6), vertical=True)
    _iron_strap(draw, (lid[2] - 62, lid[1] + 8, lid[2] - 36, lid[3] - 6), vertical=True)
    draw.rectangle((width // 2 - 34, lid[3] - 22, width // 2 + 34, lid[3] + 6), fill=IRON)
    _rivets(draw, [(width // 2 - 18, lid[3] - 8), (width // 2 + 18, lid[3] - 8)])

    # Chest body, rim, and shadowed inner walls.
    _wood_fill(draw, body, WOOD_LIGHT, rng, grain=16)
    draw.rectangle(body, outline=WOOD_DARK, width=5)
    draw.polygon(
        [
            (cavity[0] - 10, cavity[1] - 8),
            (cavity[2] + 10, cavity[1] - 8),
            (cavity[2], cavity[1] + 18),
            (cavity[0], cavity[1] + 18),
        ],
        fill=(92, 58, 30),
    )
    draw.rectangle((cavity[0] - 8, cavity[1], cavity[0] + 16, cavity[3]), fill=(108, 68, 34))
    draw.rectangle((cavity[2] - 16, cavity[1], cavity[2] + 8, cavity[3]), fill=(86, 52, 28))
    draw.rectangle((cavity[0], cavity[3] - 18, cavity[2], cavity[3] + 10), fill=(74, 46, 24))

    # Pale cloth lining: keep this region even so dark item text stays readable.
    draw.rectangle(lining, fill=LINING)
    lining_draw = ImageDraw.Draw(image)
    for y in range(lining[1] + 16, lining[3] - 12, 22):
        lining_draw.line((lining[0] + 10, y, lining[2] - 10, y), fill=(214, 196, 162), width=1)
    draw.rectangle(lining, outline=(150, 122, 82), width=3)
    draw.rectangle(
        (lining[0] + 6, lining[1] + 6, lining[2] - 6, lining[3] - 6),
        outline=(206, 188, 150),
        width=2,
    )

    # Front ironwork and lock plate sit on the lower wooden lip, below the lining.
    _iron_strap(draw, (body[0] + 28, body[3] - 42, body[2] - 28, body[3] - 16))
    lock = (width // 2 - 28, body[3] - 58, width // 2 + 28, body[3] - 18)
    draw.rounded_rectangle(lock, radius=6, fill=IRON, outline=IRON_DARK, width=2)
    draw.ellipse((width // 2 - 8, body[3] - 46, width // 2 + 8, body[3] - 30), fill=IRON_DARK)
    draw.rectangle((width // 2 - 3, body[3] - 38, width // 2 + 3, body[3] - 24), fill=RIVET)
    _iron_strap(draw, (body[0] + 10, body[1] + 18, body[0] + 38, body[3] - 12), vertical=True)
    _iron_strap(draw, (body[2] - 38, body[1] + 18, body[2] - 10, body[3] - 12), vertical=True)

    # Soften only the wood so the lining stays a clean reading surface.
    wood = image.filter(ImageFilter.SMOOTH)
    mask = Image.new("L", size, 255)
    ImageDraw.Draw(mask).rectangle(lining, fill=0)
    image = Image.composite(wood, image, mask)
    image.save(filename)


def ensure_open_chest(assets_dir=None):
    """Create the chest backdrop if missing and return its path."""
    directory = (
        Path(assets_dir) if assets_dir is not None
        else Path(__file__).resolve().parents[3] / "assets" / "ui"
    )
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "open_chest_item_management.png"
    if not path.exists():
        make_open_chest(path)
    return path


if __name__ == "__main__":
    ensure_open_chest()
