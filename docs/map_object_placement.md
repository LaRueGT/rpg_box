# Map object placement

Add an `objects` list to a cell in `data/maps/first_room.json`:

```json
"objects": [
  {
    "id": "treasure-chest",
    "model": "treasure_chest.egg",
    "x": 2,
    "y": 2,
    "search_label": "Wooden chest",
    "search": {"encounter_id": "first_room_treasure", "chance": 1.0, "repeat": true}
  }
]
```

`id` and `model` are required. `id` must be unique within the cell and cannot be
`floor` or `wall`, which are reserved search targets.

Place the `.egg` model in `assets/models`; `model` is a filename, not a path.
The map loader checks only the filename. A missing model raises an error when
the scene is built.
Move the entry to another cell to move the object. Cells use one-based coordinates:
east increases `x` and north increases `y`. With 10-foot cells, the renderer
places cell `(x, y)` at `((x - 1) * 10 - 5, (y - 1) * 10 - 5)`.

Each 10-foot cell expands into a 3×3 grid of combat squares. Object `x` and `y`
are that cell-local grid, with `0` on the west or south edge and `2` on the east
or north edge. They default to the center square `(1, 1)`. The renderer centers
the model's horizontal bounding box on the chosen square and places its lowest
point at floor height. Model dimensions are used as exported, in world units
(feet). The chest and market stall sit on the northeast square of their corner
cells; the bed sits on the southwest square.

Objects do not block movement, and entering a cell does not interact with them.
To start an encounter on entry, set the cell's own `encounter_id`, as the market
stall at `(3, 12)` does.

There are currently no per-object rotation or scale values. Multiple objects may
share a cell by using different 3×3 squares. The exploration page renders the map
layout the server sends for the current area, and the combat page renders the
combat view's map and combatant squares. Decorative encounter markers are
configured separately; see `docs/encounter_signposts.md`.

## Searching

The `Search` action in exploration lists the targets in the party's current
cell:

| Target | Where to put the discovery | Available |
| --- | --- | --- |
| Floor | `floor_search` on the cell | Always |
| Wall | `search` on a `wall` boundary | When facing a wall |
| Object | `search` on the object, with `search_label` | For every object with a `search_label` |

An object with only a `search_label` can be searched and never yields anything.
`search` without `search_label` is rejected. A discovery on an interior wall
must be identical on both sides, because shared boundaries must match.

A discovery has these fields:

- `encounter_id` (required): an ID from `data/encounters/encounters.json`.
- `chance` (default `1`): probability from 0 to 1.
- `repeat` (default `false`): allow a completed `once` encounter to start again.

Every accepted search advances the clock by ten minutes. The discovery's
`chance` is checked first, and then the encounter's own `chance` and `once`
rules apply, so both checks must pass. `repeat: false` adds no limit of its own;
a repeatable encounter can still be found again. When no encounter starts,
including when the ID is unknown, the player sees "You find nothing."

Turning or moving to another cell closes the search prompt. There is no separate
cancel action. See `docs/encounters.md` for what happens after an encounter
starts.

## Camping and rest

The `Encamp` action is available in every cell and opens the camp menu:

- `Save` is a placeholder and only reports that saving is unavailable.
- `View` opens the selected member's character sheet and returns to camp.
- `Rest` advances the clock by eight hours and fully heals every party member.
- `Exit` (or `Esc`) returns to exploration.

Set `"safe_rest": true` on a cell to mark it as a safe place to rest. It
defaults to `false`. The bed at `(1, 10)` is the only safe cell so far; its
source model is `assets/models/bed.blend`. Safety currently changes only the
camp menu's text.

`src/rules/camp_rules.py` holds these rules. Adjust `rest_duration()` to scale
rest to the healing needed. To interrupt rest in unsafe cells, check
`is_safe_rest_area()`, start an encounter, and return its ID in
`RestResult.encounter_id`; the game then leaves camp for that encounter.
`GameSession.camping` records that the party is camped.
Advance the clock through `src/rules/time_rules.py`.
