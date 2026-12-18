# Map object placement

Add an `objects` list to a cell in `data/maps/first_room.json`:

```json
"objects": [{"id": "treasure-chest", "model": "treasure_chest.egg"}]
```

Place the `.egg` model in `assets/models`; `model` is a filename, not a path.
Move the entry to another cell to move the object. Cells use one-based coordinates:
east increases `x` and north increases `y`. With 10-foot cells, the renderer
places cell `(x, y)` at `((x - 1) * 10 - 5, (y - 1) * 10 - 5)`.
It centers the model's horizontal bounding box there and places its lowest point
at floor height. Model dimensions are used as exported, in world units (feet).

These entries are visual only: they do not block movement or trigger encounters.
There are currently no per-object offsets, rotation, or scale; multiple objects in
one cell overlap at its center. The exploration page currently loads the first-room map.