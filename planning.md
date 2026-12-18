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
-    Authored the first room in `data/maps/first_room.json` with 10-foot cells, descriptions, boundaries, an exit, and encounter IDs
-    Added a presentation-neutral world-map model and validation for cell IDs, coordinates, boundaries, shared edges, start position, and exterior doors
-    Built room floors and boundaries from map data; movement checks map boundaries and successful moves show the destination cell description
-    Organized assets into textures, UI, models, and scenes; added a wooden treasure chest model in `assets/models/treasure_chest.egg`
-    Placed the chest on the floor at the center of cell `(2, 2)` using that cell's `objects` entry; model placement and validation are tested and documented in `docs/map_object_placement.md`
-   [~] Map objects are visual only: they have no collision or interaction, and placement has no per-object offset, rotation, or scale; multiple objects in one cell overlap
-    Successful cell entry triggers the one-time guard at `(1, 2)` and chest encounter at `(2, 2)`; the JSON encounter rules also support repeatable and chance-based triggers
-    Entrance and exit doors use data-driven encounters and choices; the exit boundary references its encounter. Choices can teleport and set flags; dice branches and encounter subtypes are defined
-    Opening the chest rolls independent treasure-table entries (a dagger always, a gem on 5–6 on a d6); the item-management page distributes rolled items across party members, checking capacity per item
-    Active encounters, completed encounters, and pending treasure are held in `GameSession` for in-memory resume. Leaving the treasure screen abandons unclaimed items; an empty roll still opens distribution
-   [~] Damage, direct item rewards, recruitment, and combat effects are defined but not executable. Encounter subtypes are descriptive, not separate gameplay implementations
-   [~] Normal entrance teleport is authored in encounter data, independently of map start; the legacy transition path still forces north and selects the first exterior doorway. Re-entry starts at the entrance destination rather than resuming the prior room position
-   [~] Rules/UI separation is partial: movement is in adventure rules, while turning and presentation remain UI-owned; page cleanup is still uneven
-   [~] Automated tests cover encounter rules, treasure routing and resume, item distribution, and door transitions; the reported 161-test full-suite run is historical. A complete manual playthrough is not documented
-   [ ] Persistent character/game saves; session resume does not survive restarting the application

## Plan assessment and recommended order

The treasure loop is implemented but not yet established as fun or reliable through a documented manual playthrough. Validate and harden it before adding breadth. Avoid generalized page cleanup, multiple-door support, or new encounter infrastructure unless a concrete failure blocks that work.

### Recommended next steps

1.  Manually play the existing party-to-room loop, including guard, chest, item distribution, exit, revisits, and in-memory resume; record blockers and confusing interactions.
2.  Harden the exercised path: test partial and rejected pickups, abandonment, empty rolls, repeat visits, and transitions; fix demonstrated inventory or cleanup failures without broad rewrites.
3.  Next, author a small non-combat objective and ending: add one encounter choice that sets a flag, then present a conclusion when the party returns to the entrance. Implement only the minimal flag-dependent routing needed, with tests; no new combat or general quest system.
4.  Playtest that complete short loop before deciding whether persistence, another area, or a combat slice is the most valuable next investment.

## Near-term milestone: one playable dungeon room

The implemented prototype supports selecting a party, entering the room, moving into the guard and chest encounters, distributing rolled treasure, and returning to exploration. One-time completion is recorded on encounter resolution, before distribution; taking items is per-item, and leaving discards the remainder rather than preserving a pile to revisit. The chest model itself is visual: the cell entry triggers the encounter, not interaction with the model.

This is not yet a verified playable milestone. Manually play through party creation or selection, entrance, movement, chest, distribution, return, exit and resume; check rejected pickups, revisits, partial and empty treasure, and confusing feedback. Fix reproducible blockers and transition/resource leaks rather than requiring a general page-cleanup rewrite. The current item page also supports a separate unlimited test shop; its Give action selects the first other character, and container/quantity controls are limited. Failed container moves and transfers need correctness review. `data/tables/treasure_table.csv` is not the encounter treasure source. Disk saves and combat are not required for this room.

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

## Candidate work after the next slice

These are options, not commitments or prerequisites; choose based on playtest findings.

-    Fix and test atomic inventory moves/transfers and the broken party add/remove methods; reconcile legacy and current inventory item handling.
-    Extract character-creation ability adjustments, stop the character sheet from mutating saving throws during rendering, and return presentation-neutral creation data while keeping Panda-specific formatting in the UI.
-    Make armor display use the authoritative equipment-aware calculation.
-    Extend the minimal area model with exits, terrain, elevation, doors, and other cell properties only as needed; add durable runtime state for them.
-    Implement a small combat with attack/defend, damage, victory/defeat, and tests if playtesting justifies it; encounter combat effects are currently definitions only.
-    Complete equipment/wealth/shop flow, languages, race/class abilities, and leveling beyond level 1 as needed by playtests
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

The narrow exploration prototype has map-backed movement, doors, encounters, and treasure distribution with automated coverage. The model is visual, but entering its cell triggers the chest encounter. A documented end-to-end playtest is still needed before calling the room a polished playable milestone; a short objective and conclusion can then make it an adventure rather than just a room. A full world architecture, editor, save system, and finished 3D engine are not prerequisites.

## Candidate character creation and view refinements

-   bottom navigation buttons need styling/resizing/positioning
-   add character sketches corresponding to races and classes (likely 2d)
-   prevent page 2 button before page 1 is finished