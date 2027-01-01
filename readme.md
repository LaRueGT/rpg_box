# rpg_box

A party-based fantasy RPG prototype built with Panda3D in the style of the classic Gold Box games. You can create characters, form a party, and explore one authored area with encounters, a trap, searchable treasure, a shop, and dice-roll tests. Combat is a test view with initiative and turn order for now, and progress lasts only while the game is running.

`planning.md` tracks the roadmap and `codereview.md` records known structural issues.

## Running

The project uses [uv](https://docs.astral.sh/uv/) and Python 3.14. AMY is installed from the shorepine GitHub repository because the PyPI package named `amy` is a different library. Start the game from `src/`, because it loads `../config/conf.prc` relative to the working directory:

```bash
cd src && uv run python rpg_box.py
```

Run the tests from the project root with `uv run pytest`.

## Project layout

- The game is split into a client and an in-process server that exchange requests and responses through `src/protocol/`, `src/server/`, and `src/client/` (see `docs/client_server.md`).
- `src/master_fsm.py` holds the client connection and combines three groups of screens: menus, character creation, and test pages in `src/ui_fsm.py`; party, inventory, exploration, and encounters in `src/adventure_fsm.py`; and the combat test view in `src/combat_fsm.py`.
- `src/model/` and `src/rules/` hold server-side game state and rules without depending on Panda3D. Encounter rules live in `src/rules/encounters/`.
- `src/ui/` holds pages, widgets, and XML layouts (see `docs/data_driven_ui.md`).
- `src/tools/` generates textures, sounds, synth music, and other art.
- `assets/synpresets/` holds AMY FM instrument patches, and `assets/music/` holds MIDI cues (see `docs/audio.md` and `docs/synthesizer.md`).
- `data/` holds the map, encounters, and reference tables. The combat test view is documented in `docs/combat.md`.

## Local-only references and feedback

`docs/references/` contains local reference material and is intentionally kept
out of Git, including its history. Open any referenced material from the local
folder; it is not included in repository clones. The `feedback/` folder is
also local: image files and the `Music/` samples are ignored by Git; other
non-image feedback files can still be tracked.

The cover shows the latest commit's date from Git, without changing files during a commit.
Git and repository history must be available when running the game; otherwise the date is omitted.

## Page testing

`ENABLE_TEST_PAGES` in `src/ui_fsm.py` is currently `True`. This enables the `[X] test pages` button on the main menu and start directly at the main menu. The test picker asks the server to fill a disposable sandbox with generic character, party, inventory, and adventure data where needed. Press `F10` from a test page to return to the picker; page-test changes are isolated from the normal game session. While this flag is on, matte, camp, exploration, and the paper-page screens also show a debug panel fed by one shared message buffer. Set the flag back to `False` to hide and disable the test-page controls, keep the debug panel silent, and restore the intro and cover startup flow.

## 3D exploration controls

In the first room's 3D exploration view, press `W` to move forward one 10-foot tile, `A` to turn left, `D` to turn right, and `S` to turn around. The party cannot move through the room walls; the status panel's `POS`, `FACE`, and `TIME` indicators show the current coordinates, compass direction, and time of day.

The up and down arrows select a party member, and `View` opens that member's character sheet. `Search` checks the floor, the wall ahead, or an object in the current cell and takes ten minutes. `Encamp` opens the camp menu, where `Rest` passes eight hours and fully heals the party (see `docs/map_object_placement.md`). `Test Combat` opens the combat test view (see `docs/combat.md`). `Esc` returns to the main menu, and beginning the adventure again resumes where you left off.

Matte, camp, and exploration share a tight frame: equal on-screen gaps of about 1% of the screen width around the edges and between panels, with golden-ratio splits between the art viewport, the side column, and the lower text row. The continue prompt sits on the story panel in the lower-right corner, inset from the scrollbar. Shared action bars sit in the bottom-left corner with the same 1% margins. The 3D view fills that wider, taller art panel. The lower-right panel is reserved for debug text in test mode and can later become a command console.

The exploration panel uses a GLSL shader for per-pixel lighting and generated brick and cobblestone normal maps. The maps are derived from the existing textures in memory; no texture files are overwritten. The stone shader does not yet receive cast shadows. Other objects use Panda3D's automatic shader and directional shadow light where supported; on macOS, the automatic shader may be unavailable even when GLSL works. Check the console for shader or framebuffer errors if the panel does not render correctly.

## World map and encounter data

The first room is authored in `data/maps/first_room.json`. Its 36 cells form a series of rooms joined by hallways, running north from the entrance. Coordinates are one-based cell positions, and each cell represents a 10-by-10-foot area. Every cell defines its numeric ID, description, and four directional boundaries (`wall`, `open`, or `doorway`), and may add an encounter ID, objects, search discoveries, and a `safe_rest` flag. Shared boundaries must agree in both adjacent cells; an exterior doorway names its target area.

Encounter IDs on cells, exterior doorways, and search discoveries start the matching encounter from `data/encounters/encounters.json`. Unknown IDs are ignored. Optional `event_ids` on cells are validated but not used. See `docs/encounters.md` for encounter authoring, `docs/map_object_placement.md` for objects and searching, and `docs/dice.md` for dice.

CSV and TXT reference tables are kept in `data/tables/`. The game does not load them; the rules it uses are written in code and JSON.

Procedural sound effects and AMY synthesizer music are described in `docs/audio.md` and `docs/synthesizer.md`.
