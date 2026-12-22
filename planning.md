# RPG Box development plan

## Goal and scope

Build a small, replayable party-based fantasy adventure in the spirit of the classic Gold Box games: create a party, explore a keyed area on a tactical grid, make text/menu choices, enter turn-based encounters, return to camp/town, and save the adventure. The first release should be one polished short adventure, not a general-purpose RPG engine or content editor.

The guiding rule is: prove one complete play loop before expanding the world. Every feature should be judged by whether it makes that loop more playable, testable, or authorable.

## Current state (2026-12-22)

-    Cover, intro/demo, main menu, party assignment, deletion, character sheet
-    Character creation flow: race, alignment, class, stats, adjustments, HP
-    Shared UI styling and reusable bottom action bar
-    Initial equipment/inventory model and equipment rules
-    Foundational ability, encumbrance, combat, saving throw, and leveling rules
-    Rules/UI separation is started; model and rules do not depend on Panda3D
-    In-memory `GameSession` and entrance choice leading to a basic 3D room viewport
-    Presentation-only combat test view reachable from exploration and Test Pages; it reuses the first-room scene with a north-facing orthographic camera, 5-foot grid, translucent half-height foreground walls, sample party/opponent tokens, and a Done return
-    Placeholder brick and cobblestone textures generated on adventure entry
-    Generated stone-doorway art shown in the standard left-hand matte-menu panel
-    Exploration viewport fills the art panel with matching camera aspect and padding-aware texture coordinates
-    Moved CSV/TXT reference tables to `data/tables/` and updated their references
-    Authored the first room in `data/maps/first_room.json` with 10-foot cells, descriptions, boundaries, an exit, and encounter IDs
-    Added a presentation-neutral world-map model and validation for cell IDs, coordinates, boundaries, shared edges, start position, and exterior doors
-    Built room floors and boundaries from map data; movement checks map boundaries and successful moves show the destination cell description
-    Organized assets into textures, UI, models, and scenes; added a wooden treasure chest model in `assets/models/treasure_chest.egg`
-    Placed the chest on the floor at the center of cell `(3, 6)` using that cell's `objects` entry; model placement and validation are tested and documented in `docs/map_object_placement.md`
-   [~] Map objects can be searched but have no collision; placement has no per-object offset, rotation, or scale, so multiple objects in one cell overlap
-    Successful cell entry triggers the one-time guard at `(2, 3)` and the one-time rocks-fall trap at `(2, 9)`; searching the chest triggers its encounter. Encounter rules also support repeatable and chance-based triggers
-    The rocks-fall trap makes a paralysis/petrification save for each party member, dealing 1d4 damage on failure and reporting the results. Encounter data can configure the save type and damage dice for similar hazards
-    Matte and exploration views support party selection and opening the selected member's sheet; the landscape sheet has bordered sections, a character picker, fitted text, and aligned actions
-    Party panels and the character sheet highlight current HP in bold yellow at 50% or less and red at 25% or less; the sheet adds a dark shadow for contrast
-    Entrance and exit doors use data-driven encounters and choices; the exit boundary references its encounter. Choices can teleport and set flags; dice branches and encounter subtypes are defined
-    Opening the chest rolls independent treasure-table entries (a dagger always, a gem on 5–6 on a d6); the item-management page distributes rolled items across party members, checking capacity per item
-    A shop encounter supports buying, selling, appraisal and pooling gold; stock is unlimited and shop funds persist in the in-memory session
-    Active encounters, completed encounters, pending treasure, and remaining chest contents are held in `GameSession` for in-memory resume. Searching the chest again reopens its remaining contents without rerolling; an empty roll still opens distribution
-    The session clock starts at noon and displays hours and minutes in matte and exploration views. Successful cell movement advances rounded seconds at the slowest party member's turn speed; blocked movement and idle time do not advance it
-    Exploration offers a reusable action-bar choice prompt for searching the floor, facing wall, or labeled objects. An accepted search takes ten minutes; map-defined discoveries can trigger encounters with a chance and repeat policy. Only the chest is authored as a discovery in the first room
-    Exploration uses generated stone textures with shader lighting and in-memory normal maps; platform-dependent shader and shadow behavior still needs visual validation
-    Deterministic generated footstep and button-click WAV variants live in ignored `assets/sfx`; missing files are generated at startup. Successful cell movement plays a random footstep and DirectGUI buttons use a default click sound
-    Generators are organized under `src/tools/tex`, `src/tools/drawings`, and `src/tools/sounds`; Test Pages offers separate sound, texture, and UI artwork regeneration controls
-   [~] General damage, direct item rewards, recruitment, and combat effects are defined but not executable; saving-throw damage is supported on encounter entry. Encounter subtypes are descriptive, not general gameplay implementations
-   [~] Normal entrance teleport is authored in encounter data, independently of map start; the legacy exit path selects the first exterior doorway. Re-entry starts at the entrance destination rather than resuming the prior room position
-   [~] Movement and free cardinal turning are in adventure rules; camera presentation remains UI-owned, and page cleanup is still uneven
-   [~] Automated tests cover movement, encounters, commerce, presentation and generated assets, among other areas. The latest full-suite run passed 254 tests; a complete manual playthrough is not documented
-   [ ] Persistent character/game saves; session resume does not survive restarting the application

## Plan assessment and recommended order

The treasure and shop loops are implemented but not yet established as fun or reliable through a documented manual playthrough. The combat test view is a presentation prototype, not an executable encounter: its test guard, grid, camera, cutaway walls, and controls do not implement turn order, movement, attacks, damage, victory, or defeat. Validate gameplay, visual rendering (including the combat view), and the new audio and asset workflow before adding breadth. Avoid generalized page cleanup, multiple-door support, or new encounter infrastructure unless a concrete failure blocks that work.

### Recommended next steps

1.  Use the 254-passing-test run as the current baseline; manually play the party-to-room loop, including guard, chest and distribution, trap, shop transactions, exit, revisits, and in-memory resume. Also enter and leave the combat test view from exploration and Test Pages, checking that it displays the expected room and returns without changing the exploration session. Record blockers, confusing interactions, and platform/window size.
2.  During the playtest, check party selection and sheets, HP contrast, long names, movement audio versus blocked moves, button sounds, and lighting/shadows. Visually validate the combat camera, grid coverage/alignment, and foreground wall transparency at supported sizes; its automated tests cover scene setup and cleanup, not rendered appearance. Exercise the three Test Pages regeneration controls, missing-sound startup and re-entry to regenerated views; note audible/visual failures and any platform limitations.
3.  Harden demonstrated failures with focused tests, including partial/rejected pickups, shop funds and carrying limits, trap outcomes, and transitions where needed. Decide how zero-HP characters and recovery should work before expanding damage encounters; reconcile `docs/encounters.md` and `docs/map_object_placement.md` with the implemented trap and search behavior.
4.  Then author a small non-combat objective and ending: add one encounter choice that sets a flag, then present a conclusion on return to the entrance. Implement only the minimal flag-dependent routing needed, with tests; no general quest or combat system.
5.  Playtest that complete short loop before deciding whether persistence, another area, or a combat slice is the most valuable next investment.

## Near-term milestone: one playable dungeon room

The implemented prototype supports selecting a party, entering the room, encountering the guard and rocks-fall trap, searching the chest, distributing rolled treasure, using a shop, viewing party sheets, and returning to exploration. A separate Test Combat view can be entered from exploration or Test Pages; it reuses the first room and presents a 5-foot grid, sample combatants, and a cutaway tactical camera, then returns to its caller. This is only a visual test: it is not started by the authored guard encounter and does not resolve or mutate an encounter. One-time completion is recorded on encounter resolution, before distribution; taking items is per-item, and remaining chest contents can be revisited by searching again.

This is not yet a verified playable milestone. Manually play through party creation or selection, entrance, movement, chest, distribution, shop, exit and resume; check rejected pickups, revisits, partial and empty treasure, and confusing feedback. Separately inspect the combat test view at supported sizes and confirm its exploration/Test Pages return paths. Fix reproducible blockers and transition/resource leaks rather than requiring a general page-cleanup rewrite. The item page's Give action selects the first other character, and container/quantity controls are limited. Failed container moves and transfers need correctness review. `data/tables/treasure_table.csv` is not the encounter treasure source. Disk saves and combat mechanics are not required for this room.

## Content and data architecture

Use stable IDs and typed Python domain objects at runtime. Keep three things distinct:

1.  Content definitions: areas, cells, actors, items, encounters, scenes, and transitions authored by the developer.
2.  Runtime state: current location, party condition, inventory, flags, time, opened/defeated content, and completed objectives.
3.  Presentation: Panda3D nodes, DirectGUI widgets, textures, and input mapping.

The first room is now authored in `data/maps/first_room.json`; the presentation-neutral `src/model/world_map.py` loads and validates the cell data. Cell object entries reference model filenames; the exploration renderer centers their bounding boxes in the cell and rests them on the floor. Floor, wall, and object search data can reference encounters; a labeled object without a discovery can still be searched fruitlessly. CSV/TXT reference tables live under `data/tables/`, though not all tables are loaded at runtime. Keep using small JSON definitions and typed Python objects for this first adventure rather than building a general content pipeline. SQLite is reasonable for a future editor and larger authored content, but it should sit behind repositories rather than become the game's domain model. Move to it only when content querying or a concrete editor workflow justifies it. At that point, use migrations, stable string IDs, a schema version, and an import/export path; do not store Panda3D objects or arbitrary Python code in the database.

### Architecture follow-ups for time and search

Keep rules and session state independent of Panda3D, and reuse existing map, encounter, and action-bar contracts rather than creating parallel systems. Address these seams when the next feature needs them, with focused tests rather than a speculative framework:

- Before adding more timed actions, define which actions cost time, centralize named time units and advancement/rounding policy, and test both timed and free actions. Movement and search currently mutate `elapsed_seconds` separately; turning and encounter choices currently cost no time.
- Decide whether `data/tables/movement_table.csv` or the rules code is authoritative, and test their agreement. Encounter speeds are recorded in the table but not yet used by executable movement rules.
- Keep camera headings in the UI and facing changes in rules. The legacy room entry uses the map's authored start facing; authored encounter destinations can specify their own facing.
- When a second area or new search target is needed, resolve the map from the session area and share target resolution instead of adding first-room and floor/wall/object special cases. Keep authored definitions separate from mutable discoveries and treasure state.
- Document and test how discovery chance combines with encounter chance and how search repeat interacts with encounter completion. Decide how to detect mistaken encounter references without breaking the existing reserved-unknown-ID behavior; currently a missing reference can look like an empty search. Extend outcomes beyond encounters only when traps, items, or hidden doors require them.
- Reuse the action-bar choice helper in other scenes when needed; clarify cancellation, movement while a prompt is open, cleanup, and layout for larger choice sets. Update `docs/map_object_placement.md`, which still calls all objects visual-only, when documenting search authoring.

Possible repository interfaces when justified by content or persistence needs:

-   `AreaRepository.get(area_id)`
-   `EncounterRepository.get(encounter_id)`
-   `SceneRepository.get(scene_id)`
-   `GameSaveRepository.save/load(slot)`

## Candidate work after the next slice

These are options, not commitments or prerequisites; choose based on playtest findings.

-    Fix and test atomic inventory moves/transfers and the broken party add/remove methods; reconcile legacy and current inventory item handling.
-    Extract character-creation ability adjustments, stop the character sheet from mutating saving throws during rendering, and return presentation-neutral creation data while keeping Panda-specific formatting in the UI.
-    Verify equipment-aware armor and other derived sheet values stay current across equipment changes; the sheet and party panel already use `character.armor_class`.
-    Extend the minimal area model with exits, terrain, elevation, doors, and other cell properties only as needed; add durable runtime state for them.
-    Turn the combat test view into a small playable combat slice with attack/defend, damage, victory/defeat, and tests if playtesting justifies it; the current view is presentation-only, assumes the first-room map, and is not wired to authored encounter combat effects, which remain definitions only.
-    Extend equipment/wealth/shop flow, languages, race/class abilities, and leveling beyond level 1 as needed by playtests
-    Expand executable encounter effects and subtype-specific behavior only when a concrete story, shop, travel, or skill/check encounter needs them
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
-   Full multiclass/leveling coverage before the first playable adventure
-   Large-scale procedural generation
-   Broad art production before the interaction loop is fun

## Definition of “ready” for area exploration

The narrow exploration prototype has map-backed movement, a session clock, search, doors, encounters, and treasure distribution with automated coverage. Searching the chest, not entering its cell, triggers its encounter. A documented end-to-end playtest is still needed before calling the room a polished playable milestone; a short objective and conclusion can then make it an adventure rather than just a room. A full world architecture, editor, save system, and finished 3D engine are not prerequisites.

## Candidate character creation and view refinements

-   Visually validate the redesigned landscape sheet, aligned action bar, fitted text, and wounded-HP contrast at supported sizes; retain further adjustments only where playtesting finds problems
-   add character sketches corresponding to races and classes (likely 2d)
-   prevent page 2 button before page 1 is finished