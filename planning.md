# RPG Box development plan

## Goal and scope

Build a small, replayable party-based fantasy adventure in the spirit of the
classic Gold Box games: create a party, explore a keyed area on a tactical grid,
make text/menu choices, enter turn-based encounters, return to camp/town, and
save the adventure. The first release should be one polished short adventure,
not a general-purpose RPG engine or content editor.

The guiding rule is: prove one complete play loop before expanding the world.
Every feature should be judged by whether it makes that loop more playable,
testable, or authorable.

## Current state (2026-12-14)

- [x] Cover, intro/demo, main menu, party assignment, deletion, character sheet
- [x] Character creation flow: race, alignment, class, stats, adjustments, HP
- [x] Shared UI styling and reusable bottom action bar
- [x] Initial equipment/inventory model and equipment rules
- [x] Foundational ability, encumbrance, combat, saving throw, and leveling rules
- [x] Rules/UI separation is started; model and rules do not depend on Panda3D
- [x] In-memory session and entrance choice leading to a basic 3D room viewport
- [x] Placeholder brick and cobblestone textures generated on adventure entry
- [~] The viewport's room and camera are hardcoded rather than driven by session
      and area data; grid movement and encounters remain
- [~] Some rules and state mutation still live in UI pages; page cleanup is
      inconsistent across FSM transitions
- [ ] Persistent character/game saves

## Near-term milestone: one playable dungeon room

This is the next meaningful milestone: create or select a party, enter the
dungeon, navigate one small room, find and resolve a pile-of-treasure event,
and return to exploration with the result preserved in the running session.
Disk saves, combat, and a general-purpose encounter framework are not required.

### 1. Make page transitions reliable

- [ ] Give every page explicit, idempotent cleanup for its own listeners, tasks,
      widgets, and rendering resources; have the FSM invoke it on every exit.
- [ ] Test repeated page transitions and shutdown, including the exploration
      viewport, so old input handlers and resources do not accumulate.

### 2. Establish authoritative room and session state

- [x] Introduce `GameSession` with party, area, position, facing, and event flags;
      route the entrance choice through a tested command/result boundary.
- [ ] Define the smallest presentation-independent area needed for the existing
      2-by-2 room: stable ID, 10-foot cells, boundaries, start, and a keyed
      treasure location. Keep authored area data separate from runtime state.
- [ ] Render the room and camera from area data and session position/facing,
      rather than duplicating them in the exploration page. Keep the existing
      2D party/status/action panels and sky-backed 3D viewport.
- [ ] Test room layout, starting position and facing, and viewport updates from
      session state, including returning to an existing room.

### 3. Keep game behavior independent of the GUI

- [ ] Make pages translate inputs into commands and render results; move game
      decisions and state mutation into rules or small application services.
      Extract character-creation ability adjustments and stop the character
      sheet from mutating saving throws during rendering.
- [ ] Return presentation-neutral character-creation data from rules and keep
      Panda-specific color formatting in the UI. Keep the model and rules usable
      by a replacement GUI; avoid a large framework or wholesale rewrite.
- [ ] Add headless tests for extracted behavior and domain boundaries, plus
      focused UI integration tests where needed.

### 4. Navigate the room

- [ ] Implement and test movement, turning, facing, and wall collision against
      the room definition, including rejected moves without state mutation.
- [ ] Connect exploration controls and a simple action log to those commands;
      update the viewport from the resulting session state.

### 5. Find and resolve treasure

- [ ] Add a deterministic treasure pile at a room location and an inspect or
      search action that opens a simple non-combat scene with an explicit choice.
- [ ] Resolve the choice in rules or a service, record the reward and event
      outcome in session state, and return to exploration. Revisiting or repeating
      the action must not award the same treasure twice.
- [ ] Test trigger conditions, accepted and rejected choices, reward application,
      return to the room, and one-time resolution without Panda3D. Exercise the
      complete create/select party-to-treasure flow in a focused integration test.

### 6. Playtest and polish the slice

- [ ] Play through party creation or selection, entrance, movement, treasure, and
      return to exploration; address blockers and confusing feedback.
- [ ] Clean up or consciously scope lint and type diagnostics without turning
      static-analysis work into a rewrite.

## Content and data architecture

Use stable IDs and typed Python domain objects at runtime. Keep three things
distinct:

1. Content definitions: areas, cells, actors, items, encounters, scenes, and
   transitions authored by the developer.
2. Runtime state: current location, party condition, inventory, flags, time,
   opened/defeated content, and completed objectives.
3. Presentation: Panda3D nodes, DirectGUI widgets, textures, and input mapping.

SQLite is reasonable for a future editor and for larger authored content, but
it should sit behind repositories rather than become the game's domain model.
Start with in-memory definitions (and optionally JSON fixtures), adding a small
repository only when useful. Move to SQLite when there are enough entities to
benefit from querying or when the editor has a concrete workflow.
At that point, use migrations, stable string IDs, a schema version, and an
import/export path; do not store Panda3D objects or arbitrary Python code in
the database.

Possible repository interfaces when justified by content or persistence needs:

- `AreaRepository.get(area_id)`
- `EncounterRepository.get(encounter_id)`
- `SceneRepository.get(scene_id)`
- `GameSaveRepository.save/load(slot)`

## After the dungeon slice

- [ ] Fix and test atomic inventory moves/transfers and the broken party
      add/remove methods; reconcile legacy and current inventory item handling.
- [ ] Make armor display use the authoritative equipment-aware calculation.
- [ ] Extend the minimal area model with exits, terrain, elevation, doors, and
      other cell properties only as needed; add durable runtime state for them.
- [ ] Introduce a broader encounter interface when a second encounter needs it;
      add a small combat with attack/defend, damage, victory/defeat, and tests.
- [ ] Complete equipment/wealth/shop flow, languages,
      race/class abilities, and leveling beyond level 1 as needed by playtests
- [ ] Generalize encounter types: combat, story, shop, treasure, travel, and
      skill/check outcomes
- [ ] Add save/load for `GameSession`; then add campaign/world progression
- [ ] Add a country/wilderness map using the same area/transition contracts
- [ ] Add town/camp screens and travel procedures
- [ ] Extract repeated character-selection grids and character-creation pickers,
      and consider a shared encounter layout with interchangeable art and 3D
      components; prefer composition and avoid building a UI framework in advance
- [ ] Review the two-way model/rules dependencies and introduce application
      services where they clarify ownership rather than add indirection.
- [ ] Improve startup paths, asset preparation and shutdown as needed for
      reliable distribution and testing; preserve selected-character context
      when navigating from the character sheet to item management.
- [ ] Build an editor only after authoring the first adventure exposes the
      actual editing pain points

## Explicitly deferred

- Physics-based dice simulation
- Character-sheet export
- A generalized visual editor
- Full multiclass/leveling coverage before the first playable encounter
- Large-scale procedural generation
- Broad art production before the interaction loop is fun

## Definition of “ready” for area exploration

The project is ready now for a narrow exploration prototype, provided it is
kept to one test area. It is not ready for a full world architecture or editor
because runtime state, persistence, encounter contracts, and map transitions
have not yet been exercised. The next success criterion is a 10–15 minute
vertical slice, not a finished 3D engine.


## Character Creation and View refinements
- bottom navigation buttons need styling/resizing/positioning
- ass character sketches corresponding to races and classes (likely 2d)
- prevent page 2 button before page 1 is finished