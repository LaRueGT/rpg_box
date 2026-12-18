# RPG Box development plan

## Goal and scope

Build a small, replayable party-based fantasy adventure in the spirit of the classic Gold Box games: create a party, explore a keyed area on a tactical grid, make text/menu choices, enter turn-based encounters, return to camp/town, and save the adventure. The first release should be one polished short adventure, not a general-purpose RPG engine or content editor.

The guiding rule is: prove one complete play loop before expanding the world. Every feature should be judged by whether it makes that loop more playable, testable, or authorable.

## Current state (2026-12-18)

-    Cover, intro/demo, main menu, party assignment, deletion, character sheet
-    Character creation flow: race, alignment, class, stats, adjustments, HP
-    Shared UI styling and reusable bottom action bar
-    Initial equipment/inventory model and equipment rules
-    Foundational ability, encumbrance, combat, saving throw, and leveling rules
-    Rules/UI separation is started; model and rules do not depend on Panda3D
-    In-memory `GameSession` and entrance choice leading to a basic 3D room viewport
-    Placeholder brick and cobblestone textures generated on adventure entry
-    Generated stone-doorway art shown in the standard left-hand matte-menu panel
-    Exploration viewport fills the art panel with matching camera aspect and padding-aware texture coordinates
-    Moved CSV/TXT reference tables to `data/tables/` and updated their references
-    Authored the first room in `data/maps/first_room.json` with 10-foot cells, descriptions, coordinates, boundaries, an exit target, and a reserved treasure encounter ID
-    Added a presentation-neutral world-map model and validation for cell IDs, coordinates, boundaries, shared edges, start position, and exterior doors
-    Built room floors and boundaries from map data; movement checks map boundaries and successful moves show the destination cell description
-    Organized assets into textures, UI, models, and scenes; added a wooden treasure chest model in `assets/models/treasure_chest.egg`
-    Placed the chest on the floor at the center of cell `(2, 2)` using that cell's `objects` entry; model placement and validation are tested and documented in `docs/map_object_placement.md`
-   [~] Map objects are visual only: they have no collision or interaction, and placement has no per-object offset, rotation, or scale; multiple objects in one cell overlap
-   [~] The map's `start.facing` is authored but room entry still hardcodes north; exit-choice resolution assumes the map has only one exterior doorway
-   [~] The chest encounter ID is content data only: there is no inspect/search interaction, treasure outcome, or reward yet
-   [~] Rules/UI separation is partial: movement is in adventure rules, while turning and presentation remain UI-owned; page cleanup is still uneven
-    Persistent character/game saves

## Plan assessment and recommended order

The map-backed room, movement, and viewport now include a map-placed 3D chest. The model is a visual milestone, not an interactive encounter: its cell has a reserved encounter ID, but that ID does not trigger behavior. The remaining gap in the one-room milestone is the playable treasure loop. Implement that narrow vertical slice next, including only the session, transition, and inventory work it needs.

Do not put generalized page cleanup, multiple-door support, or a broad encounter framework ahead of the treasure loop unless a concrete failure blocks it. Keep the character-creation and character-sheet cleanup below outside this critical path. Persistence and an editor remain deferred.

### Recommended next steps

1.  Connect an explicit inspect/search action in the chest's cell to `first_room_treasure`; choose how the player is prompted and author a concrete reward with explicit quantity, weight, and value.
2.  Resolve that choice in headless rules, with carrying-capacity checks and an all-or-nothing pickup; record the event only after a successful take.
3.  Add the focused choice UI and return to exploration, then test repeat visits, rejected pickups, and the complete party-to-treasure flow.
4.  Play the slice before taking on object collision or transforms, general inventory fixes, generalized encounters, additional areas, or persistence.

## Near-term milestone: one playable dungeon room

This is the next meaningful milestone: create or select a party, enter the dungeon, navigate the authored room, inspect or search the chest, resolve a take/leave choice, and return to exploration with the outcome preserved in the running session. Basic map-backed navigation is already present; the treasure interaction and reward resolution are not. Disk saves, combat, and a general-purpose encounter framework are not required.

### 1. Make page transitions reliable

-    Give every page explicit, idempotent cleanup for its own listeners, tasks, widgets, and rendering resources; have the FSM invoke it on every exit.
-    Test repeated page transitions and shutdown, including the exploration viewport, so old input handlers and resources do not accumulate.

This remains useful hardening, but it is not currently the critical path for the treasure slice. Keep it focused on a reproducible leak or transition failure.

### 2. Establish authoritative room and session state

-    Introduce `GameSession` with party, area, position, facing, and event flags; route the entrance choice through a tested command/result boundary.
-    Define the first room as presentation-independent JSON data with stable cell IDs, 10-foot cells, descriptions, boundaries, start, exit target, and a reserved treasure encounter ID; keep runtime state in `GameSession`.
-    Render floors and boundaries from map data and update the viewport from session position/facing, retaining the existing 2D panels and 3D view.
-    Load `.egg` objects named by map cells and center them on the floor; the first room includes a wooden chest in cell `(2, 2)`.
-    Test map validation, movement/layout, descriptions, transitions, and viewport behavior.
-   [~] Entry uses the authored start position but currently forces north instead of applying `start.facing`; leaving and re-entering resets position to the map start. Decide whether revisits should resume before adding that behavior.

### 3. Keep game behavior independent of the GUI

-   [~] Movement is handled by adventure rules, but turning and presentation stay in the exploration page. For treasure behavior, keep decisions and state mutation in rules or a small service, with the page translating input and rendering results; avoid a broad framework or wholesale rewrite.
-    Add headless tests for extracted behavior and domain boundaries, plus focused UI integration tests where needed.

### 4. Navigate the room

-    Implement map-backed forward movement and wall collision; successful moves update session position, facing remains session state, and cell descriptions update on arrival.
-   [~] Turning and key controls work in the exploration UI, but turning is not a rules command and there is no separate action log. Extract only what the treasure interaction needs; add broader action-command handling if another feature demonstrates the need.

### 5. Find and resolve treasure

-    Place a visual chest model at the authored treasure location.
-    Add a deterministic treasure reward and an inspect or search action that opens a simple non-combat scene with an explicit choice.
-    Connect the authored `first_room_treasure` ID to that interaction; today it is inert data, and the chest's cell description is flavor text only.
-    Define the reward with explicit item quantity, weight, and value; do not rely on default item weights. Decide whether coins are inventory items or a separate balance that contributes to encumbrance.
-    Resolve a take/leave choice in a headless command that checks the location and the chosen character's carrying capacity. Apply a taken reward atomically; a rejected pickup must leave the pile, inventory, and event state unchanged. Record the outcome only after successful resolution, return to exploration, and prevent revisits from awarding the same treasure twice.
-    Decide whether an overloaded character must leave the whole pile intact or may take part and return for the remainder; the whole-pile option is the smaller first slice.
-    Use an encounter-specific choice screen, reusing the item page's visual styling rather than its test-shop logic. Fix inventory transaction or weight inconsistencies only where the treasure path needs them.
-    Test trigger conditions, take/leave choices, exact and exceeded capacity, unchanged state on rejection, repeat visits, and return to exploration without Panda3D. Exercise the complete create/select party-to-treasure flow in a focused integration test.

The current item manager is a test picker, not a shop or loot interface: items are free, it starts with the first character, and it lacks character, container, and quantity controls. Items with unspecified weights use the equipment and treasure tables, or share a single 80-coin miscellaneous allowance. Failed moves/transfers still have correctness gaps. `data/tables/treasure_table.csv` is not loaded at runtime. Keep full containers, trading, and shop economy outside this milestone unless the chosen treasure path requires them.

### 6. Playtest and polish the slice

-    Play through party creation or selection, entrance, movement, treasure, and return to exploration; address blockers and confusing feedback.
-    Clean up or consciously scope lint and type diagnostics without turning static-analysis work into a rewrite.

## Content and data architecture

Use stable IDs and typed Python domain objects at runtime. Keep three things distinct:

1.  Content definitions: areas, cells, actors, items, encounters, scenes, and transitions authored by the developer.
2.  Runtime state: current location, party condition, inventory, flags, time, opened/defeated content, and completed objectives.
3.  Presentation: Panda3D nodes, DirectGUI widgets, textures, and input mapping.

The first room is now authored in `data/maps/first_room.json`; the presentation-neutral `src/model/world_map.py` loads and validates the cell data. Cell object entries reference model filenames; the exploration renderer centers their bounding boxes in the cell and rests them on the floor. They are separate from encounter IDs and do not themselves define gameplay behavior. CSV/TXT reference tables live under `data/tables/`, though not all tables are loaded at runtime. Keep using small JSON definitions and typed Python objects for this first adventure rather than building a general content pipeline. SQLite is reasonable for a future editor and larger authored content, but it should sit behind repositories rather than become the game's domain model. Move to it only when content querying or a concrete editor workflow justifies it. At that point, use migrations, stable string IDs, a schema version, and an import/export path; do not store Panda3D objects or arbitrary Python code in the database.

Possible repository interfaces when justified by content or persistence needs:

-   `AreaRepository.get(area_id)`
-   `EncounterRepository.get(encounter_id)`
-   `SceneRepository.get(scene_id)`
-   `GameSaveRepository.save/load(slot)`

## After the dungeon slice

-    Fix and test atomic inventory moves/transfers and the broken party add/remove methods; reconcile legacy and current inventory item handling.
-    Extract character-creation ability adjustments, stop the character sheet from mutating saving throws during rendering, and return presentation-neutral creation data while keeping Panda-specific formatting in the UI.
-    Make armor display use the authoritative equipment-aware calculation.
-    Extend the minimal area model with exits, terrain, elevation, doors, and other cell properties only as needed; add durable runtime state for them.
-    Introduce a broader encounter interface when a second encounter needs it; add a small combat with attack/defend, damage, victory/defeat, and tests.
-    Complete equipment/wealth/shop flow, languages, race/class abilities, and leveling beyond level 1 as needed by playtests
-    Generalize encounter types: combat, story, shop, treasure, travel, and skill/check outcomes
-    Add save/load for `GameSession`; then add campaign/world progression
-    Add a country/wilderness map using the same area/transition contracts
-    Add town/camp screens and travel procedures
-    Extract repeated character-selection grids and character-creation pickers, and consider a shared encounter layout with interchangeable art and 3D components; prefer composition and avoid building a UI framework in advance
-    Review the two-way model/rules dependencies and introduce application services where they clarify ownership rather than add indirection.
-    Improve startup paths, asset preparation and shutdown as needed for reliable distribution and testing; preserve selected-character context when navigating from the character sheet to item management.
-    Build an editor only after authoring the first adventure exposes the actual editing pain points

## Explicitly deferred

-   Physics-based dice simulation
-   Character-sheet export
-   A generalized visual editor
-   Full multiclass/leveling coverage before the first playable encounter
-   Large-scale procedural generation
-   Broad art production before the interaction loop is fun

## Definition of “ready” for area exploration

The project is ready for a narrow exploration prototype in one test area: map-backed movement, cell descriptions, wall collision, and the basic entrance and exit flow are implemented and covered by tests. A chest model is also placed from map data, but it is visual only. It is not yet a playable adventure slice because the authored treasure ID is inert and there is no resolved encounter/reward flow; only the current single-room transition has been exercised. The next success criterion is a 10–15 minute party-to-treasure vertical slice, not a full world architecture, editor, save system, or finished 3D engine.

## Character Creation and View refinements

-   bottom navigation buttons need styling/resizing/positioning
-   add character sketches corresponding to races and classes (likely 2d)
-   prevent page 2 button before page 1 is finished