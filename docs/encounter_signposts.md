### Exploration encounter signposts

`ENCOUNTER_SIGNPOSTS` in `src/ui/pages/exploration_page.py` associates an
encounter ID with its label, `(x, y)` offset in feet from the cell center,
and Panda3D heading in degrees. Add an entry to mark another cell encounter
or object search encounter; all matching cells receive a sign. An unmatched
ID produces no sign. Signs are decorative and remain after an encounter is
completed; they do not change movement, search, or encounter rules.

The model is expected at `assets/models/encounter_signpost.egg`, upright on
Z with its floor-centered origin and front facing negative Y. Its parchment
spans x=-0.8..0.8 and z=1.65..2.75. Caveat text is centered and fitted to
that area at y=-0.16, and rotates with the sign. Until the model is supplied,
the scene uses a simple temporary card-based stand-in; no asset is generated.