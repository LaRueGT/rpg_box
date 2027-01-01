# Drama dice assets

Generated art for the drama-roll dialog (`src/ui/drama_roll_dialog.py`) lives in
`assets/textures/drama_dice/`; standalone Panda3D models live in
`assets/models/drama_dice/`. The dialog uses only the 2D images. The icons have transparent backgrounds. Dice
numbers use the bundled EB Garamond font. The current dice palette is inspired
by the dark violet facets and pale markings in `docs/references/roll_dialog.png`.

## Inventory

| Asset | Model | Icon / texture |
| --- | --- | --- |
| Coin flip | `coinflip.egg` | `coinflip.png`, `coin_heads.png`, `coin_tails.png` |
| d4 | `d4.egg` | `d4.png`, `d4_faces.png`, `d4_roll_faces.png` |
| d6 | `d6.egg` | `d6.png`, `d6_faces.png`, `d6_roll_faces.png` |
| d8 | `d8.egg` | `d8.png`, `d8_faces.png`, `d8_roll_faces.png` |
| d10 ones | `d10.egg` | `d10.png`, `d10_faces.png`, `d10_roll_faces.png` |
| d10 tens | `d10_percentile_tens.egg` | `d10_percentile_tens.png`, `d10_percentile_tens_faces.png`, `d10_percentile_tens_roll_faces.png` |
| d12 | `d12.egg` | `d12.png`, `d12_faces.png`, `d12_roll_faces.png` |
| d20 | `d20.egg` | `d20.png`, `d20_faces.png`, `d20_roll_faces.png` |
| Percentile pair | — | `percentile.png` |

The d6 uses classic pip arrangements rather than printed numerals. `coin_heads.png`
and `coin_tails.png` are photographic reliefs of the obverse and reverse of a
1932 Washington quarter; `coinflip.png` shows both. The photographs are stored
under `assets/textures/drama_dice/source/` and are converted to grayscale,
metal-tinted, and alpha-masked during generation.

The quarter source images are from Wikimedia Commons:
[obverse](https://commons.wikimedia.org/wiki/File:1932_Washington_quarter_obverse.jpg)
and [reverse](https://commons.wikimedia.org/wiki/File:1932_Washington_quarter_reverse.jpg).
Both Commons pages identify the images as public domain; the coin
photographs are credited there to Numismatic Guaranty Corporation.

The percentile ones die is marked 1–10 and the tens die 00, 10, …, 90. Treat
the ones die's 10 as zero when combining the pair; `00` on the tens die with
`10` on the ones die represents 100.

All PNGs in `assets/textures/drama_dice/` are generated and ignored by Git.
The quarter source photographs remain tracked. When a drama-roll dialog opens,
it generates any missing dice images and models with the default palette and
leaves existing files untouched. The Test Pages regeneration controls do not
cover these assets.

## Result-facing die sprites

Each `*_roll_faces.png` is a transparent four-column atlas of rendered die
views. Tiles are ordered by the corresponding face texture's labels; the d6
order is `1, 6, 2, 5, 3, 4`. The drama-roll dialog selects the tile matching
the stored result, and percentile rolls show the tens and ones dice separately.
A coin result shows `coin_heads.png` or `coin_tails.png`. `FACE_LABELS` in the
dialog must keep the same order as the generator.
Use the existing image's UV range to select a tile rather than cropping a new
PNG for each outcome. Regenerating the dice also regenerates these sheets with
the chosen body, marking, and edge colors.

## Drama-roll encounter data

Encounters with `"subtype": "drama_roll"` define the die, target, strict
comparison, and whether the target is shown in a `drama_roll` object:

```json
"drama_roll": {
  "die": "d20",
  "target": 12,
  "comparison": "above",
  "reveal_target": true
}
```

Supported dice are `coinflip`, `d4`, `d6`, `d8`, `d10`, `d12`, `d20`, and
`percentile`. Targets are numeric and must be within the die's range;
`comparison` is `above` or `below`, with equality failing either check. Set
`reveal_target` to `false` to conceal both the target and comparison direction.
Percentile rolls use the tens die plus the ones die, with `00` and a ones face
of `10` representing 100. Coin values are heads = 1 and tails = 2.
`src/rules/dice.py` defines these dice and performs the rolls. The dialog
does not start a synth music cue; see `docs/audio.md`.

All four fields are required, and targets may be fractional. The dialog shows
the encounter's `name` and `text`; its `art` appears only when the dialog opens
over a matte scene outside the first room. Rolling plays a dice sound, or a coin
sound for `coinflip`. The first room's eight test encounters all reveal their
target and use `above`. `docs/encounters.md` describes the roll lifecycle.

## Recoloring

The generator rewrites the PNGs and `.egg` models together, so model textures
stay synchronized with their icons. Run it from the project root, specifying
any six-digit RGB hex values (with or without `#`):

```bash
uv run python src/tools/generate_drama_dice.py \
  --body-color '#514d63' \
  --mark-color '#e6e1ef' \
  --edge-color '#aaa4bc' \
  --metal-color '#b8b8b5'
```

The defaults above provide violet die bodies, pale markings, brighter bevels,
and a silver quarter. The options control the die body, number and pip
markings, bevels/outlines, and the photographic quarter tint respectively. An
optional `--output-root` writes the same relative asset folders under another
project root; quarter source images are read from this repository's
`assets/textures/drama_dice/source/` folder. Add `--missing-only` to generate
only absent files, for example after cloning the repository; without it, all
PNG and model outputs are regenerated using the selected palette.

## Model notes

Models are centered at the origin and use Z-up coordinates. Dice face labels
are texture-mapped individually; keep their atlas PNGs at the relative paths
in the `.egg` files when relocating models. The coin is a thin round disk with
separate textured heads and tails and a faceted edge. Face-number placement is
for presentation and does not specify a physical numbering or probability
standard.