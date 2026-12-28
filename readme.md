rpg_box

experimenting with panda 3d while I study
There isn't much of anything here at the moment

## Local-only references and feedback

`docs/references/` contains local reference material and is intentionally kept
out of Git, including its history. Open any referenced material from the local
folder; it is not included in repository clones. The `feedback/` folder is
also local for image files, which are ignored by Git; non-image feedback files
can still be tracked.

The cover shows the latest commit's date from Git, without changing files during a commit.
Git and repository history must be available when running the game; otherwise the date is omitted.

## Page testing

Set `ENABLE_TEST_PAGES = True` in `src/master_fsm.py` to enable the `[X] test pages` button on the main menu and start directly at the main menu. The test picker opens each existing game page with generic character, party, inventory, and adventure data where needed. Press `F10` from a test page to return to the picker; page-test changes are isolated from the normal game session. Set the flag back to `False` to hide and disable the test-page controls and restore the intro and cover startup flow.

## 3D exploration controls

In the first room's 3D exploration view, press `W` to move forward one 10-foot tile, `A` to turn left, `D` to turn right, and `S` to turn around. The party cannot move through the room walls; the status panel's `POS` and `FACE` indicators show the current coordinates and compass direction.

The exploration panel uses a GLSL shader for per-pixel lighting and generated brick and cobblestone normal maps. The maps are derived from the existing textures in memory; no texture files are overwritten. The stone shader does not yet receive cast shadows. Other objects use Panda3D's automatic shader and directional shadow light where supported; on macOS, the automatic shader may be unavailable even when GLSL works. Check the console for shader or framebuffer errors if the panel does not render correctly.

## World map data

The first room is authored in `data/maps/first_room.json`. Coordinates are one-based cell positions, and each cell represents a 10-by-10-foot area. Every cell defines its numeric ID, description, four directional boundaries (`wall`, `open`, or `doorway`), and optional encounter/event IDs. Shared boundaries must agree in both adjacent cells; an exterior doorway names its target area. Encounter IDs are content placeholders only and are not executed yet. Existing CSV and TXT reference tables are kept in `data/tables/`.