import math
import random
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

def add_paper_grain(img, intensity=8):
    """Adds subtle organic fiber noise across the paper surface."""
    width, height = img.size
    noise = Image.effect_noise((width, height), intensity).convert("L")
    # Blend faint grain onto the warm base
    grain_layer = Image.merge("RGB", (noise, noise, noise))
    return Image.blend(img, grain_layer, alpha=0.04)

def draw_graph_grid(img, minor_step=16, major_every=4):
    """Draws cyan-blue minor and major engineering/graph paper lines."""
    width, height = img.size
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    minor_color = (140, 195, 220, 75)   # Faint cyan
    major_color = (105, 170, 205, 130)  # Darker cyan every 4th line

    # Leave a realistic 32px unprinted paper margin around the edges
    margin = 32

    for i, x in enumerate(range(margin, width - margin + 1, minor_step)):
        color = major_color if i % major_every == 0 else minor_color
        line_w = 2 if i % major_every == 0 else 1
        draw.line([(x, margin), (x, height - margin)], fill=color, width=line_w)

    for i, y in enumerate(range(margin, height - margin + 1, minor_step)):
        color = major_color if i % major_every == 0 else minor_color
        line_w = 2 if i % major_every == 0 else 1
        draw.line([(margin, y), (width - margin, y)], fill=color, width=line_w)

    return Image.alpha_composite(img.convert("RGBA"), overlay)

def add_coffee_stain(img, center, radius):
    """Draws a realistic coffee ring with a faint interior and dark dried rim."""
    width, height = img.size
    stain = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(stain)

    cx, cy = center
    segments = 90

    # Generate an irregular organic polygon for the mug rim
    rim_points = []
    for i in range(segments):
        angle = (i / segments) * math.tau
        # Combine low-frequency wobble with tiny jitters
        wobble = (
            math.sin(angle * 3 + random.random() * 0.2) * (radius * 0.04)
            + math.cos(angle * 7) * (radius * 0.02)
            + random.uniform(-1.5, 1.5)
        )
        r = radius + wobble
        rim_points.append((cx + math.cos(angle) * r, cy + math.sin(angle) * r))

    # 1. Faint coffee wash inside the ring
    draw.polygon(rim_points, fill=(135, 92, 52, 22))

    # 2. Blurred outer stain bleed
    blur_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    blur_draw = ImageDraw.Draw(blur_layer)
    blur_draw.line(rim_points + [rim_points[0]], fill=(115, 72, 35, 85), width=7)
    blur_layer = blur_layer.filter(ImageFilter.GaussianBlur(radius=3.5))

    # 3. Crisp dark dried coffee edge (multiple thin overlapping passes)
    for offset in range(3):
        shifted = [(x + random.uniform(-1, 1), y + random.uniform(-1, 1)) for x, y in rim_points]
        draw.line(shifted + [shifted[0]], fill=(95, 55, 22, 65), width=2)

    combined = Image.alpha_composite(img.convert("RGBA"), blur_layer)
    return Image.alpha_composite(combined, stain)

def generate_character_sheet(filename="graph_sheet.png", width=1024, height=1326):
    # Warm off-white paper base (#F8F5EC)
    paper = Image.new("RGB", (width, height), (248, 245, 236))

    # 1. Add paper fiber texture
    paper = add_paper_grain(paper)

    # 2. Draw graph paper grid
    sheet = draw_graph_grid(paper, minor_step=16, major_every=4)

    # 3. Add 1-2 randomized coffee stains near the margins/corners
    stain_x = random.choice([random.randint(120, 260), random.randint(width - 260, width - 120)])
    stain_y = random.choice([random.randint(120, 300), random.randint(height - 300, height - 120)])
    sheet = add_coffee_stain(sheet, center=(stain_x, stain_y), radius=random.randint(85, 130))

    # Optional smaller splash droplet nearby
    drop_x = stain_x + random.randint(-140, 140)
    drop_y = stain_y + random.randint(-140, 140)
    sheet = add_coffee_stain(sheet, center=(drop_x, drop_y), radius=random.randint(12, 24))

    sheet.convert("RGB").save(filename, quality=95)
    print(f"Saved {filename} ({width}x{height})")


def ensure_paper(assets_dir=None, pages=("chargen_1", "chargen_2", "character_sheet", "item_management")):
    """Create missing graph-paper assets and return their paths by page name."""
    directory = Path(assets_dir) if assets_dir is not None else Path(__file__).resolve().parents[2] / "assets" / "ui"
    pages = tuple(pages)
    if any(not isinstance(page, str) or not page or page in (".", "..")
           or "/" in page or "\\" in page for page in pages):
        raise ValueError("page names must be nonempty file names")
    directory.mkdir(parents=True, exist_ok=True)
    result = {}
    for page in pages:
        path = directory / f"graph_sheet_{page}.png"
        if not path.exists():
            generate_character_sheet(path)
        result[page] = path
    return result


if __name__ == "__main__":
    ensure_paper()
