import random
from pathlib import Path
from PIL import Image, ImageDraw

# Dark blue ballpoint pen ink (R, G, B, Alpha)
PEN_INK = (26, 56, 140, 210)
DARK_INK = (35, 35, 40, 220)


def jittered_line(draw, p1, p2, color, width=3, passes=2, wobble=1.8):
    """Draws a line with slight hand-drawn wobble and overlapping pen strokes."""
    for _ in range(passes):
        x1 = p1[0] + random.uniform(-wobble, wobble)
        y1 = p1[1] + random.uniform(-wobble, wobble)
        x2 = p2[0] + random.uniform(-wobble, wobble)
        y2 = p2[1] + random.uniform(-wobble, wobble)

        # Add a midpoint bend so lines aren't laser-straight
        mx = (x1 + x2) / 2 + random.uniform(-wobble, wobble)
        my = (y1 + y2) / 2 + random.uniform(-wobble, wobble)

        draw.line(
            [(x1, y1), (mx, my), (x2, y2)], fill=color, width=width, joint="curve"
        )


def make_checkbox(filename, checked=False, size=64):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    pad = 12
    tl, tr = (pad, pad), (size - pad, pad)
    br, bl = (size - pad, size - pad), (pad, size - pad)

    # Draw 4 slightly imperfect sides
    jittered_line(draw, tl, tr, DARK_INK, width=3)
    jittered_line(draw, tr, br, DARK_INK, width=3)
    jittered_line(draw, br, bl, DARK_INK, width=3)
    jittered_line(draw, bl, tl, DARK_INK, width=3)

    if checked:
        # Draw a messy hand-drawn checkmark that slightly overshoots the box
        p_start = (pad + 2, size * 0.52)
        p_mid = (size * 0.44, size - pad - 2)
        p_end = (size - pad + 6, pad - 4)
        jittered_line(draw, p_start, p_mid, PEN_INK, width=4, passes=2, wobble=1.5)
        jittered_line(draw, p_mid, p_end, PEN_INK, width=4, passes=2, wobble=1.5)

    img.save(filename)


def make_radio(filename, checked=False, size=64):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    pad = 12

    # Draw 2 overlapping slightly offset ellipses for a hand-drawn circle
    for _ in range(2):
        ox = random.uniform(-1.5, 1.5)
        oy = random.uniform(-1.5, 1.5)
        draw.ellipse(
            [pad + ox, pad + oy, size - pad + ox, size - pad + oy],
            outline=DARK_INK,
            width=3,
        )

    if checked:
        # Scribble a rough dot inside
        c_pad = 21
        for _ in range(3):
            ox = random.uniform(-1.5, 1.5)
            oy = random.uniform(-1.5, 1.5)
            draw.ellipse(
                [c_pad + ox, c_pad + oy, size - c_pad + ox, size - c_pad + oy],
                fill=PEN_INK,
            )

    img.save(filename)


def make_underline(filename, width=256, height=48):
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    y = height // 2
    # Two quick pen strokes underneath a button label
    jittered_line(
        draw, (12, y), (width - 12, y - 2), DARK_INK, width=3, passes=2, wobble=2.0
    )
    jittered_line(
        draw, (24, y + 6), (width - 28, y + 5), DARK_INK, width=2, passes=1, wobble=1.5
    )
    img.save(filename)


def ensure_drawings(assets_dir=None, variants=5):
    """Create missing control textures and return their paths by control state."""
    if variants < 1:
        raise ValueError("variants must be positive")
    directory = Path(assets_dir) if assets_dir is not None else Path(__file__).resolve().parents[2] / "assets" / "ui"
    directory.mkdir(parents=True, exist_ok=True)
    controls = {
        "hand_box_empty": (make_checkbox, {"checked": False}),
        "hand_box_checked": (make_checkbox, {"checked": True}),
        "hand_radio_empty": (make_radio, {"checked": False}),
        "hand_radio_checked": (make_radio, {"checked": True}),
        "hand_underline": (make_underline, {}),
    }
    result = {}
    for name, (generate, options) in controls.items():
        paths = [directory / f"{name}_{index}.png" for index in range(1, variants + 1)]
        for path in paths:
            if not path.exists():
                generate(path, **options)
        result[name] = paths
    return result


if __name__ == "__main__":
    ensure_drawings()
    print("Generated hand-drawn UI textures!")
