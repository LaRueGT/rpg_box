from pathlib import Path

from PIL import Image, ImageDraw


GUARD_SIZE = (128, 192)
GUARD_SCALE = 4


def make_chainmail_guard(filename):
    """Draw a full-length guard in chainmail and a construction hard hat."""
    image = Image.new("RGBA", GUARD_SIZE, (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    outline = (36, 34, 33)

    # Trousers and heavy leather boots.
    draw.polygon([(43, 122), (85, 122), (84, 157), (79, 169),
                  (68, 169), (64, 139), (60, 169), (48, 169), (43, 157)],
                 fill=(67, 65, 60), outline=outline, width=2)
    draw.line([(64, 137), (64, 152)], fill=(37, 37, 36), width=2)
    for x in (45, 68):
        draw.polygon([(x + 3, 160), (x + 15, 160), (x + 16, 177),
                      (x + 19, 181), (x + 19, 185), (x, 185), (x, 181)],
                     fill=(74, 52, 39), outline=outline, width=2)
        draw.line((x + 2, 181, x + 17, 181), fill=(120, 84, 55), width=2)

    # The hauberk includes sleeves; the ring pattern is clipped to its silhouette.
    mail_shape = [(44, 58), (53, 54), (75, 54), (84, 58), (96, 65),
                  (101, 100), (90, 103), (86, 88), (87, 130),
                  (41, 130), (42, 88), (38, 103), (27, 100), (32, 65)]
    mask = Image.new("L", GUARD_SIZE, 0)
    ImageDraw.Draw(mask).polygon(mail_shape, fill=255)
    mail = Image.new("RGBA", GUARD_SIZE, (105, 113, 114, 255))
    rings = ImageDraw.Draw(mail)
    for y in range(55, 132, 4):
        for x in range(25 + (2 if (y // 4) % 2 else 0), 104, 5):
            rings.arc((x, y, x + 4, y + 5), 0, 300, fill=(57, 65, 67), width=1)
            rings.point((x + 1, y), fill=(174, 181, 178))
    image.paste(mail, (0, 0), mask)
    draw = ImageDraw.Draw(image)
    draw.line(mail_shape + [mail_shape[0]], fill=outline, width=2)
    draw.line([(42, 75), (42, 88)], fill=(63, 70, 71), width=2)
    draw.line([(86, 75), (86, 88)], fill=(63, 70, 71), width=2)

    # Hands, belt, and a simple buckle.
    for x in (27, 90):
        draw.polygon([(x, 101), (x + 10, 102), (x + 10, 112),
                      (x + 7, 116), (x + 2, 115), (x, 111)],
                     fill=(185, 130, 95), outline=outline, width=2)
    draw.rectangle((41, 105, 87, 112), fill=(81, 52, 34), outline=outline, width=2)
    draw.rectangle((59, 105, 69, 112), fill=(185, 151, 77), outline=outline)
    draw.rectangle((62, 107, 66, 110), fill=(81, 52, 34))

    # Neck, ears, face and short hair make the figure read as a man.
    draw.rectangle((56, 49, 72, 60), fill=(174, 116, 84), outline=outline, width=2)
    draw.polygon([(49, 29), (79, 29), (79, 47), (74, 55), (68, 58),
                  (60, 58), (54, 55), (49, 47)],
                 fill=(198, 146, 109), outline=outline, width=2)
    draw.rectangle((46, 37, 50, 45), fill=(178, 122, 91), outline=outline)
    draw.rectangle((78, 37, 82, 45), fill=(178, 122, 91), outline=outline)
    draw.rectangle((49, 30, 79, 35), fill=(68, 48, 37))
    draw.line((53, 39, 59, 39), fill=(64, 45, 36), width=2)
    draw.line((69, 39, 75, 39), fill=(64, 45, 36), width=2)
    draw.point((56, 42), fill=outline)
    draw.point((72, 42), fill=outline)
    draw.line([(64, 42), (62, 48), (66, 48)], fill=(145, 94, 72))
    draw.line((59, 52, 69, 52), fill=(100, 58, 47), width=2)

    # Yellow hard hat: domed shell, raised central ridge and projecting brim.
    draw.pieslice((45, 11, 83, 49), 180, 360, fill=(235, 182, 20), outline=outline, width=2)
    draw.rectangle((45, 27, 83, 33), fill=(235, 182, 20), outline=outline, width=2)
    draw.polygon([(59, 12), (62, 9), (67, 9), (70, 12), (70, 28), (59, 28)],
                 fill=(255, 211, 38), outline=(145, 103, 13))
    draw.line((62, 12, 62, 26), fill=(255, 231, 103))
    draw.polygon([(43, 29), (85, 29), (90, 33), (88, 36), (40, 36), (38, 33)],
                 fill=(250, 198, 24), outline=outline, width=2)
    draw.line((42, 32, 86, 32), fill=(255, 225, 75))

    image = image.resize(
        (GUARD_SIZE[0] * GUARD_SCALE, GUARD_SIZE[1] * GUARD_SCALE),
        Image.Resampling.NEAREST,
    )
    image.save(filename)


def ensure_chainmail_guard(assets_dir=None):
    """Create the guard asset if missing and return its path."""
    directory = (Path(assets_dir) if assets_dir is not None
                 else Path(__file__).resolve().parents[3] / "assets" / "characters")
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "chainmail_guard.png"
    if not path.exists():
        make_chainmail_guard(path)
    return path


if __name__ == "__main__":
    ensure_chainmail_guard()