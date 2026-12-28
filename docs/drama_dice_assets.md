# Drama dice assets

Generated art for the planned drama-roll interface lives in
`assets/textures/drama_dice/`; standalone Panda3D models live in
`assets/models/drama_dice/`. The icons have transparent backgrounds. Dice
numbers use the bundled EB Garamond font. The current dice palette is inspired
by the dark violet facets and pale markings in `docs/references/roll_dialog.png`.

## Inventory

| Asset | Model | Icon / texture |
| --- | --- | --- |
| Coin flip | `coinflip.egg` | `coinflip.png`, `coin_heads.png`, `coin_tails.png` |
| d4 | `d4.egg` | `d4.png`, `d4_faces.png` |
| d6 | `d6.egg` | `d6.png`, `d6_faces.png` |
| d8 | `d8.egg` | `d8.png`, `d8_faces.png` |
| d10 ones | `d10.egg` | `d10.png`, `d10_faces.png` |
| d10 tens | `d10_percentile_tens.egg` | `d10_percentile_tens.png`, `d10_percentile_tens_faces.png` |
| d14 | `d14.egg` | `d14.png`, `d14_faces.png` |
| d20 | `d20.egg` | `d20.png`, `d20_faces.png` |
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
`assets/textures/drama_dice/source/` folder.

## Model notes

Models are centered at the origin and use Z-up coordinates. Dice face labels
are texture-mapped individually; keep their atlas PNGs at the relative paths
in the `.egg` files when relocating models. The coin is a thin round disk with
separate textured heads and tails and a faceted edge. The d14 has 14 numbered
kite-shaped faces. Face-number placement is for presentation and does not
specify a physical numbering or probability standard.