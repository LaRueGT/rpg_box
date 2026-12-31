# Exploration encounter signposts

`ENCOUNTER_SIGNPOSTS` in `src/rules/signposts.py` associates an
encounter ID with its label, `(x, y)` offset in feet from the cell center,
and Panda3D heading in degrees. Add an entry to mark another cell encounter
or object search encounter; all matching cells receive a sign. Floor, wall,
and doorway encounters are not matched. An unmatched ID produces no sign.
The server sends clients only the signs listed here, so other encounters stay
hidden. Signs are decorative and remain after an encounter is completed; they do not
change movement, search, or encounter rules. The combat view reuses the same
scene, so signs appear there too.

The guard, chest, rocks-fall trap, and eight drama-roll tests currently have
signs, each 3 feet east of the cell center and facing south. The market stall
has none.

The model is `assets/models/encounter_signpost.egg`, upright on
Z with its floor-centered origin and front facing negative Y. Its parchment
spans x=-0.8..0.8 and z=1.65..2.75. Caveat text is centered and fitted to
that area at y=-0.16, and rotates with the sign. If the model file is missing,
the scene uses a simple card-based stand-in; no asset is generated.
