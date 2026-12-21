from pathlib import Path

from PIL import Image, ImageDraw


DOORWAY_SIZE = (128, 96)
DOORWAY_SCALE = 4


def make_stone_doorway(filename):
    """Draw a pixel-art stone arch and save it as a crisp, enlarged image."""
    image = Image.new("RGB", DOORWAY_SIZE, (39, 36, 34))
    draw = ImageDraw.Draw(image)

    # Lay in uneven stone blocks behind the doorway.
    for row, y in enumerate((5, 23, 41, 59, 77)):
        offset = 12 if row % 2 else 0
        for x in range(-12 + offset, DOORWAY_SIZE[0], 24):
            shade = 73 + ((row * 17 + x * 3) % 23)
            draw.rectangle((x, y, x + 23, y + 17), fill=(shade, shade - 3, shade - 5))
            draw.line((x, y, x + 23, y), fill=(shade + 13, shade + 10, shade + 8))
            draw.line((x + 23, y, x + 23, y + 17), fill=(shade - 12, shade - 13, shade - 13))

    # A deep passage is framed by a broad stone arch and blocky voussoirs.
    draw.pieslice((27, 8, 101, 88), 180, 360, fill=(104, 100, 91))
    draw.rectangle((27, 48, 101, 85), fill=(104, 100, 91))
    draw.pieslice((36, 17, 92, 83), 180, 360, fill=(22, 23, 24))
    draw.rectangle((36, 46, 92, 83), fill=(22, 23, 24))

    for index, (x, y) in enumerate(((34, 30), (41, 18), (53, 12), (67, 11),
                                    (80, 16), (90, 27))):
        shade = 133 if index % 2 == 0 else 119
        draw.rectangle((x, y, x + 9, y + 8), fill=(shade, shade - 5, shade - 10))
        draw.line((x, y, x + 8, y), fill=(157, 151, 139))
        draw.line((x + 8, y, x + 8, y + 7), fill=(84, 81, 76))

    # Recessed jambs, a worn threshold, and a flagstone floor anchor the view.
    draw.rectangle((27, 48, 35, 83), fill=(116, 111, 101))
    draw.rectangle((93, 48, 101, 83), fill=(83, 80, 74))
    draw.line((35, 49, 35, 82), fill=(157, 149, 134), width=2)
    draw.line((93, 49, 93, 82), fill=(61, 59, 55), width=2)
    draw.rectangle((22, 83, 106, 88), fill=(145, 137, 121))
    draw.line((22, 83, 106, 83), fill=(190, 177, 152))
    draw.rectangle((0, 89, 127, 95), fill=(57, 55, 51))
    draw.line((0, 89, 127, 89), fill=(103, 97, 86))
    for x in (18, 45, 75, 111):
        draw.line((x, 90, x - 5, 95), fill=(83, 78, 70))

    image = image.resize(
        (DOORWAY_SIZE[0] * DOORWAY_SCALE, DOORWAY_SIZE[1] * DOORWAY_SCALE),
        Image.Resampling.NEAREST,
    )
    image.save(filename)


def ensure_stone_doorway(assets_dir=None):
    """Create the doorway asset if missing and return its path."""
    directory = (Path(assets_dir) if assets_dir is not None
                 else Path(__file__).resolve().parents[3] / "assets" / "scenes")
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "stone_doorway.png"
    if not path.exists():
        make_stone_doorway(path)
    return path


if __name__ == "__main__":
    ensure_stone_doorway()