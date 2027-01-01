# RPG Box development plan

## Goal and scope

Build a small, replayable party-based fantasy adventure in the spirit of the classic Gold Box games: create a party, explore a keyed area on a tactical grid, make text/menu choices, enter turn-based encounters, return to camp/town, and save the adventure. The first release should be one polished short adventure, not a general-purpose RPG engine or content editor.

The guiding rule is: prove one complete play loop before expanding the world. Every feature should be judged by whether it makes that loop more playable, testable, or authorable.

## Current state (2027-01-01)

-    Core screen and navigation flows for cover, intro/demo, main menu, party assignment, deletion, character sheet, creation, and inventory
-    All current DirectGUI page trees are XML-backed, including cover, menu, party, creation, sheet, inventory, narrative/test pages, the shared matte scene layout, the combat page, and the shared paper-page chrome; typed options, named controls, callbacks, radio groups, and reusable templates keep presentation definitions separate from page behavior. The modal drama-roll dialog is built in code
-    Intro, cover, and narrative fill a shared 1% content box above the reserved action-bar band. Cover uses `CONTENT_BOUNDS`; narrative keeps a 1% gap between art and the scrollable text row
-    Exploration and combat use responsive `Viewport3D` widgets; exploration retains its matte composition, while combat has a standalone viewport-and-text layout with a replaceable bottom action bar
-    Matte, camp, and exploration share a tight frame with about 1% screen margins and gaps, golden-ratio splits among the art viewport, side column, and lower text row, and a bottom-right debug panel that shows the shared debug-message buffer only while `ENABLE_TEST_PAGES` is on
-    Character creation, the character sheet, and item/shop pages share a paper-page layout: the SAFE-sized sheet is scaled onto the upper-left of the 1% content box, and the remaining right-hand column holds a party panel above a debug panel. Chargen shows a read-only party summary; the sheet and item pages use a matte-style selectable party list. Give-to buttons remain on the item page. Those debug panels also show the shared buffer only in test mode
-    Character creation flow: race, alignment, class, stats, adjustments, HP
-    Shared UI styling and reusable bottom action bar, styled for every layout by `src/ui/layouts/action_bar_theme.xml`
-    Initial equipment/inventory model and equipment rules
-    Foundational ability, encumbrance, combat, saving throw, and leveling rules
-    `src/rules/dice.py` owns all in-game rolls, chance checks, and random choices, with injectable rollers for deterministic tests (see `docs/dice.md`)
-    Rules/UI separation is complete for the current screens; model and rules do not depend on Panda3D, and client code does not import model, rules, or server code
-    An in-process client/server boundary (`src/protocol/`, `src/server/`, `src/client/`) covers exploration, encounters, drama rolls, camp, adventure routing, treasure, shops, inventory, the roster and party, character sheets, character creation, combat test fights, and test-page fixtures, with a silent sign-in handshake on the cover's Play button; see `docs/client_server.md`. `tests/test_architecture.py` enforces the import split and has no remaining exemptions
-    `MasterFSM` remains the single Panda3D state switcher and holds the client connection; menu, chargen, and test-page screens live in `ui_fsm.py`, party/encounter/inventory/exploration flow lives in `adventure_fsm.py`, and the combat test-view lifecycle lives in `combat_fsm.py`
-    In-memory `GameSession` and entrance choice leading to a basic 3D room viewport
-    Combat test view reachable from exploration and Test Pages; it reuses the first-room scene with an orthographic top-down camera, a five-foot material grid on traversable floors, tiled stone beyond map bounds, boundary-aware framing, translucent foreground cutaways, sample party/opponent tokens, a turn box on the active combatant, and a Done return action. See `docs/combat.md`
-    `src/model/combat.py` holds `CombatState` on the session. Opening the test view starts a fight if needed, places party and a Test Guard with `src/rules/combat_spawning.py`, and rolls individual 1d6 initiative with tie rerolls. **Act** completes the current turn; after the last turn a new 10-second round rerolls initiative. Movement, attacks, damage, and authored encounter combat are not implemented. Rounds do not yet advance the adventure clock
-    Placeholder brick and cobblestone textures generated on adventure entry
-    Generated stone-doorway art shown in the standard left-hand matte-menu panel
-    Exploration viewport fills the art panel with matching camera aspect and padding-aware texture coordinates
-    Moved CSV/TXT reference tables to `data/tables/` and updated their references
-    Authored the first room in `data/maps/first_room.json` with 36 10-foot cells across three rooms joined by hallways, descriptions, boundaries, an exit, and encounter IDs
-    Added a presentation-neutral world-map model and validation for cell IDs, coordinates, boundaries, shared edges, start position, exterior doors, objects, and search discoveries
-    Built room floors and boundaries from map data; movement checks map boundaries and successful moves show the destination cell description
-    Organized assets into textures, UI, models, and scenes; added treasure chest, market stall, signpost, character, and dice models in `assets/models/`
-    Placed the chest at `(3, 6)` and the market stall at `(3, 12)` using each cell's `objects` entry; model placement, validation, and search authoring are documented in `docs/map_object_placement.md`. Decorative encounter signposts are configured in code (see `docs/encounter_signposts.md`)
-   [~] Labeled map objects can be searched but have no collision; placement has no per-object offset, rotation, or scale, so multiple objects in one cell overlap
-    Successful cell entry triggers the one-time guard at `(2, 3)` and the one-time rocks-fall trap at `(2, 9)`, the repeatable shop at `(3, 12)`, and repeatable drama rolls around `(2, 17)`; searching the chest triggers its encounter. Encounter rules also support chance-based triggers
-    Encounter code is split into definitions (`src/model/encounter.py`), JSON loading (`src/rules/encounter_data.py`), trigger and resolution entry points (`src/rules/encounter_rules.py`), and one module per subtype in `src/rules/encounters/` (see `docs/encounters.md`)
-    The first-room dice test area exercises drama rolls with eight dice types and a result retained until continued. All eight authored tests reveal their target; concealed targets are supported and covered by automated tests. Completion reports the result but does not apply authored success/failure consequences
-    The rocks-fall trap makes a paralysis/petrification save for each party member, dealing 1d4 damage on failure and reporting the results. Encounter data can configure the save type and damage dice for similar hazards
-    Matte and exploration views support party selection and opening the selected member's sheet; the landscape sheet has bordered sections, a selectable party panel, fitted text, and aligned actions. Opening Manage Items from the sheet still starts item management on the first listed character
-    Matte, paper-page, and character-sheet HP values highlight current HP in bold yellow at 50% or less and red at 25% or less; the sheet adds a dark shadow for contrast
-    Entrance and exit doors use data-driven encounters and choices; the exit boundary references its encounter. Choices can teleport, set flags, open treasure, and open shops, and can branch on a dice roll. Flags are stored but nothing reads them yet
-    Opening the chest rolls independent treasure-table entries (a dagger always, a gem on 5–6 on a d6); the item-management page distributes rolled items across party members, checking capacity per item
-    Shop encounters support buying, selling, optional appraisal, and pooling gold; stock is unlimited and shop funds persist in the in-memory session. The authored market stall has unlimited funds and no appraisal
-    Active encounters, completed encounters, pending treasure and shops, drama-roll results, and remaining chest contents are held in typed `GameSession` fields for in-memory resume. Searching the chest again reopens its remaining contents without rerolling; an empty roll still opens distribution
-    The session clock starts at noon and displays hours and minutes in matte and exploration views. Successful cell movement advances rounded seconds at the slowest party member's turn speed; blocked movement and idle time do not advance it
-    Exploration offers an action-bar choice prompt for searching the floor, facing wall, or labeled objects. An accepted search takes ten minutes; map-defined discoveries can trigger encounters with a chance and repeat policy. Only the chest is authored as a discovery in the first room
-    Exploration uses generated stone textures with shader lighting and in-memory normal maps; platform-dependent shader and shadow behavior still needs visual validation
-    Deterministic generated footstep, button-click, dice-roll, and coin WAV variants live in ignored `assets/sfx`; missing files are generated at startup. Successful cell movement plays a random footstep, drama rolls play a dice or coin sound, and DirectGUI buttons use a default click sound
-    AMY FM patches in `assets/synpresets` and MIDI cues in `assets/music` supply short dungeon-synth music and a few synth effects. The client plays those cues live through AMY when audio is available and falls back to rendered WAVs otherwise. Combat plays only the opening jingle; treasure, trap, shop, camp, and other encounters choose a cue from screen and encounter subtype. Combat **Act** plays a short synth hit. See `docs/audio.md` and `docs/synthesizer.md`
-    Most generators are organized under `src/tools/tex`, `src/tools/drawings`, and `src/tools/sounds`, with wrappers at their old paths; the drawing and drama-dice generators remain in `src/tools/`; Test Pages offers separate sound, texture, and UI artwork regeneration controls, and **Regenerate Sounds** rebuilds procedural WAVs, authored MIDI scores, and synth fallbacks
-   [~] General damage, direct item rewards, recruitment, and combat effects are defined but not executable; saving-throw damage is supported on encounter entry. Each subtype has its own rules module, but only drama rolls currently behave differently by subtype; otherwise effects and entry damage decide behavior
-   [~] Normal entrance teleport is authored in encounter data, independently of map start. The legacy `apply_choice()` path remains on the server for test-page room entry, and its exit, which selects the first exterior doorway, is offered only for a doorway without an encounter. Re-entry starts at the entrance destination rather than resuming the prior room position
-   [~] Movement and free cardinal turning are in adventure rules; camera presentation remains UI-owned, and page cleanup is still uneven
-   [~] Automated tests cover movement, encounters, commerce, presentation, XML layouts, paper-page placement, 1% remaining-page frames, responsive viewports, generated assets, and synth presets/MIDI rendering, among other areas. On 2027-01-01 on macOS, 502 tests passed. A complete manual playthrough, listen-through, and cross-size UI review are not documented
-   [ ] Persistent character/game saves; session resume does not survive restarting the application

## Plan assessment and recommended order

The treasure and shop loops are implemented but not yet established as fun or reliable through a documented manual playthrough. The combat test view is not an authored encounter: it shows a standalone 3D viewport on the left and text on the right, with an orthographic top-down camera, boundary-aware panning, a five-foot material grid on traversable floor, a tiled exterior floor without grid lines, foreground wall cutaways, sample tokens, initiative order, and a Done action. It is not started by the authored guard encounter and does not implement movement, attacks, damage, victory, or defeat. The server stores `CombatState`, places tokens with `src/rules/combat_spawning.py`, and sends that fight through `GetCombatView`. Drama rolls now have a first-room dice test area, but their results do not yet trigger authored consequences. Short AMY music cues now mark combat entry, treasure, traps, shops, camp, and other encounters; they still need a documented listen-through. The UI direction is sufficiently established to plan the rules separately; validate gameplay, visual rendering (including combat), audio, and the asset workflow before adding implementation breadth. Avoid generalized page cleanup, multiple-door support, or new encounter infrastructure unless a concrete failure blocks that work.

The XML-driven UI migration is complete for the current DirectGUI page trees, including the nested exploration/combat viewports, fitted party/status content, 1% intro/cover/narrative frames, and the shared paper-page chrome. The next UI investment is validation: visually inspect representative screens at supported sizes, including chargen, sheet, inventory, and the remaining SAFE menu pages; check readability/contrast and navigation; and verify repeated page creation/destruction, especially the nested matte character sheet. XML is an authoring boundary for fixed presentation; dynamic data, rules, 3D scenes, and responsive calculations remain in Python. Build a visual editor or a more general layout framework only after real authoring friction demonstrates the need.

### Recommended next steps

1.  Manually inspect representative XML screens (intro, cover, narrative, main menu, party assignment, deletion, creation, sheet, inventory, matte, exploration, combat, and test pages) at supported window sizes, including 16:9 and 4:3. Check readable text and contrast, long names/status text, paper-page scaling, party and debug panels, resizing, navigation, and repeated entry/exit for leaked widgets, tasks, cameras, or buffers. Record platform and window size with any visual issue, and add focused regressions for reproducible failures.
2.  Manually play the party-to-room loop, including guard, chest and distribution, trap, shop transactions, exit, revisits, and in-memory resume. Also enter and leave the combat test view from exploration and Test Pages, checking that it displays the expected room, shows initiative and the active-turn box, advances turns with **Act**, and returns without changing the exploration session. Exercise the first-room drama-roll test area on repeat visits: check the visible targets, that movement and `Esc` are blocked while the dialog is open, and that the result stays until continuing. Concealed targets and resume after an interruption are covered by automated tests and cannot be reached in normal play with the current content. Record blockers and confusing interactions.
3.  During that playtest, check party selection and sheets, the paper-page party list on chargen, sheet, and items, HP contrast, long names, sheet-to-items character context, movement audio versus blocked moves, button and dice sounds, lighting/shadows, and combat camera framing, floor grid, turn box, cutaways, and exterior floor. Listen for the combat-entry jingle without a looping bed, treasure/trap/shop/camp/encounter cues, the combat Act hit, dice or coin sounds on drama rolls without a synth music cue, and a quiet shell with no AMY "synth not defined" messages. Exercise the three Test Pages regeneration controls, missing-sound startup, drama-dice generated assets, and re-entry to regenerated views; automated viewport tests cover setup and cleanup, not rendered appearance or mix.
4.  Harden demonstrated gameplay failures with focused tests, including partial/rejected pickups, shop funds and carrying limits, trap outcomes, and transitions where needed. Decide how zero-HP characters and recovery should work before expanding damage encounters, and update the matching doc whenever behavior changes.
5.  Before continuing the combat rules roadmap below, settle the remaining open decisions: the exact OSE reference, enemy definitions, and how victory, defeat, and flight hand back to encounter flow. Session combat state, placement, individual initiative, and turn advancement are already in the test view. The roadmap still needs tactical movement, armor, and melee, and defers morale, missile, and spell implementation.
6.  Author a small non-combat objective and ending as a separate near-term gameplay priority: add one encounter choice that sets a flag, then present a conclusion on return to the entrance. Implement only the minimal flag-dependent routing needed, with tests; no general quest system. Flags can already be set, and `resume()` in `src/rules/adventure_flow.py` is the one place that restarts `entrance_door` whenever the party returns to the entrance, so choose the ending there.
7.  Playtest that complete short loop before choosing the implementation timing for combat rules, persistence, or another area.
8.  When an encounter needs a roll-driven branch, add only the minimal authored drama-roll success/failure consequence needed (for example, an optional locked chest that opens on success and remains closed on failure). Reuse existing encounter effects where practical; test both outcomes and exactly-once behavior, and do not make the roll block adventure completion or introduce a general quest/check framework.

## Near-term milestone: one playable dungeon room

The implemented prototype supports selecting a party, entering the room, encountering the guard and rocks-fall trap, searching the chest, distributing rolled treasure, using a shop, viewing party sheets, and returning to exploration. A separate Test Combat view can be entered from exploration or Test Pages; it reuses the first-room scene in a standalone viewport-and-text layout, frames the active combatant, shades a five-foot grid only on traversable floor, tiles the surrounding floor without grid lines, cuts away foreground walls, displays sample tokens, shows initiative order, and returns to its caller with Done. This remains a test fight: it is not started by the authored guard encounter, does not resolve an authored combat effect, and does not implement movement, attacks, or damage. One-time completion is recorded on encounter resolution, before distribution; taking items is per-item, and remaining chest contents can be revisited by searching again.

This is not yet a verified playable milestone. Manually play through party creation or selection, entrance, movement, chest, distribution, shop, exit and resume; check rejected pickups, revisits, partial and empty treasure, and confusing feedback. Separately inspect the combat test view at supported sizes and confirm its exploration/Test Pages return paths. Fix reproducible blockers and transition/resource leaks rather than requiring a general page-cleanup rewrite. The item page's Give action lets the player pick a recipient, but the page has no container, quantity, or unequip controls. Failed transfers now restore an item's placement; failed container moves, and giving away a container that holds items, still need correctness review. `data/tables/treasure_table.csv` is not the encounter treasure source. Disk saves and combat mechanics are not required for this room.

## Combat rules roadmap (planning only)

Combat should follow the user's OSE/B/X-inspired procedure, with the refinements below treated as the project's requested rules. The current combat test view already stores fight state, places combatants, rolls individual initiative, and advances turns. Declarations, movement, attacks, damage, and encounter handoff are not implemented. Before continuing, record the exact OSE reference/edition and resolve the remaining open interpretations below rather than implying the prototype already follows the full procedure.

### Ten-second round procedure

1. **Declarations:** Before initiative, each spellcaster announces a planned spell. A declared spell is lost if its caster takes damage or fails a saving throw before their side's spellcasting phase. A caster cannot move during a round in which they cast. Any combatant already engaged within five feet of an enemy also declares either a Fighting Withdrawal or Retreat.
2. **Side initiative:** Determine which side acts first. Resolve that side's entire turn before giving the other side the same ordered set of phases.
3. **Each side's phases:**
   1. **Monster morale:** If a morale check is triggered (examples: the first death on a side or half the force becoming incapacitated), roll 2d6; a result higher than the monster's Morale score means the monsters flee or surrender.
   2. **Movement:** Unengaged combatants move up to encounter speed, typically one third of dungeon exploration speed. Engaged combatants carry out their declared option: Fighting Withdrawal moves backward at half encounter speed if a clear path exists; Retreat moves at full speed and gives opponents an immediate attack at +2 to hit, ignoring shield AC.
   3. **Missile attacks:** Combatants not engaged in melee may fire ranged weapons. Apply the requested range modifiers (+1 short, 0 medium, -1 long), Dexterity, and cover.
   4. **Spellcasting:** Resolve declared spells that have not been disrupted; casters do not move in a casting round.
   5. **Melee attacks:** Combatants within five feet of an enemy make close-combat attacks, applying Strength modifiers to attack and damage.

Morale, missile attacks, and spell effects remain explicit in the round order and eventual integration design, but are deferred beyond the initial initiative/movement/armor/melee implementation slice. The Retreat reaction is a movement requirement, not a second initiative phase.

### Incremental implementation milestones

1. **Dedicated combat state and encounter lifecycle.** `[~]` `CombatState` now lives on `GameSession`, the test view starts a fight through `GetCombatView`, initiative and turn order are rules-owned, and `CombatPage` renders that view. Still needed: start combat through the `Combat` effect in `rules/encounters/combat.py`, add a combat phase in `rules/adventure_flow.py`, keep declarations and per-round resources on the state, link the fight to the originating encounter, and return victory, defeat, flight, or surrender through encounter flow. Disk persistence is not currently available.
   - **Accept when:** encounter entry creates exactly one active state with valid sides and positions; page entry/re-entry does not reset or own it; completion hands a defined outcome back to encounter flow and clears/resolves the state; model/rules tests run without Panda3D.
2. **Declarations, side initiative, and phase advancement.** Add a ten-second round lifecycle with declarations committed before initiative, side initiative, and explicit advancement through morale, movement, missile, spellcasting, and melee slots for the winning side and then the other side. Start with deferred-phase hooks rather than implementing morale, missile attacks, or spell effects. Reset per-round declarations/resources at the proper boundary and define how a round advances the session clock.
   - **Accept when:** deterministic dice tests prove initiative order and a complete phase trace; declarations precede initiative, one side completes all phases before the other, deferred phases can be skipped cleanly, and the new round resets only round-scoped state. The test view currently uses individual 1d6 initiative with tie rerolls and no Dexterity modifier; side initiative, modifiers, and the requested OSE procedure remain later decisions unless they are adopted sooner.
3. **Five-foot tactical movement.** Use encounter speed (the reference table gives 40 feet per round for 120-foot turn speed, i.e. one third) rather than treating `Character.movement_rate` as encounter speed. Resolve each ten-foot `WorldMap` cell into five-foot tactical positions and enforce map boundaries, occupancy, and legal paths, reusing the existing placement foundation in `rules/combat_spawning.py`. Determine engagement from the agreed five-foot adjacency rule. Implement ordinary movement, Fighting Withdrawal at half speed with a clear backward path, and Retreat at full speed; record/queue the immediate +2 reaction while melee resolution is supplied by milestone 4.
   - **Accept when:** focused tests cover movement budget, five-foot subcells, map edges and walls, occupied destinations, path obstruction, an unengaged move, valid/blocked Fighting Withdrawal, and full-speed Retreat that requests the correctly modified reaction. Use `WorldMap.boundary_at` as the map-boundary authority.
4. **Equipment-aware descending AC and melee.** Combine existing THAC0 lookup foundations with equipped armor/shield and Dexterity AC adjustments, Strength attack/damage modifiers, weapon damage, `Character.damage_taken`, and incapacitation. Connect player intent/results to the existing action bar and encounter flow. Complete the Retreat reaction here so its +2 attack modifier is applied while shield AC is ignored.
   - **Accept when:** deterministic cases cover armor and shield changes to descending AC, normal and retreat defenses, attack modifiers and hit/miss edges, weapon damage, HP changes and incapacitation; combat actions produce visible, state-backed feedback without moving rule ownership into the page.
5. **Deferred phase behavior.** After the core slice, implement the previously reserved morale, missile, and spell phases against the established state/turn contracts: morale triggers and 2d6 outcomes; non-engaged missile attacks with range, Dexterity, and cover modifiers; spell declaration, interruption after damage or a failed save before casting, and no movement during a casting round.
   - **Accept when:** each phase has deterministic tests for its trigger/eligibility, modifiers and negative cases, and remains in the same declared side/phase order.

### Existing foundations, dependencies, and open decisions

- `GameSession` now holds `CombatState` for the test fight, including combatants, squares, initiative, turn order, round number, and a log. The encounter `Combat` effect is still a definition, not an executable combat lifecycle, and the authored guard encounter does not use it. Keep the state dedicated and rules-owned: `rules/combat_rules.py` starts and advances the test fight today; later `rules/encounters/combat.py` should create it from an authored encounter, the server should keep validating combat requests, `adventure_fsm.py` and `combat_fsm.py` should handle screen routing, and `CombatPage` should only present the server's view and send requests.
- Reuse `rules/dice.py` for every roll, `rules/combat_rules.py`'s THAC0 table/lookup, `rules/ability_rules.py`'s Strength, Dexterity, and initiative modifiers, `rules/equipment_rules.py`'s descending armor/shield calculations, and `Character.damage_taken`/`current_hp`. `Item` and `data/tables/weapons_table.csv` currently have no weapon damage dice.
- `Character.movement_rate` and `rules/encumbrance_rules.py` represent exploration/turn movement; `data/tables/movement_table.csv` separately records encounter rates. `WorldMap` cells are ten feet and `WorldMap.boundary_at` describes their edges, so tactical five-foot positions must bridge rather than replace the existing exploration map. `rules/combat_spawning.py` already provides party/enemy placement on five-foot squares. `CombatState` stores those squares, but combatants do not move yet.
- Resolve before implementation: the exact OSE reference/edition and 1e refinements; initiative dice, modifiers and ties; how the ten-second round affects the session clock; morale triggers, whose Morale score is checked, and flee versus surrender outcomes; five-foot adjacency, diagonals, occupancy and movement costs; clear-path rules and the number/timing of Retreat reactions; source and representation for weapon damage; attack-roll edge cases; zero-HP outcomes; enemy definitions/stats; and combat exit/victory/defeat handoff. Keep these as decisions, not assumed implemented rules.

```mermaid
graph LR
Encounter --> Session
Session --> CombatState
CombatPage --> Client
Client --> Server
Server --> CombatRules
CombatRules --> CombatState
CombatRules --> MapEquipment
Server --> CombatPage
```

## Content and data architecture

Use stable IDs and typed Python domain objects at runtime. Keep three things distinct:

1.  Content definitions: areas, cells, actors, items, encounters, scenes, and transitions authored by the developer.
2.  Runtime state: current location, party condition, inventory, flags, time, opened/defeated content, and completed objectives.
3.  Presentation: Panda3D nodes, DirectGUI widgets, textures, and input mapping.

The first room is now authored in `data/maps/first_room.json`; the presentation-neutral `src/model/world_map.py` loads and validates the cell data. Cell object entries reference model filenames; the exploration renderer centers their bounding boxes in the cell and rests them on the floor. Floor, wall, and object search data can reference encounters; a labeled object without a discovery can still be searched fruitlessly. CSV/TXT reference tables live under `data/tables/` and are not loaded at runtime. Keep using small JSON definitions and typed Python objects for this first adventure rather than building a general content pipeline. SQLite is reasonable for a future editor and larger authored content, but it should sit behind repositories rather than become the game's domain model. Move to it only when content querying or a concrete editor workflow justifies it. At that point, use migrations, stable string IDs, a schema version, and an import/export path; do not store Panda3D objects or arbitrary Python code in the database.

### Client/server boundary follow-ups

Build new gameplay as requests to the server (see `docs/client_server.md`), including combat rules when they are implemented. The client/server conversion of the current screens is complete: `tests/test_architecture.py` has no remaining exemptions.

Networking, real accounts, and asynchronous calls stay out of scope; the sign-in handshake marks where accounts will plug in.

### Architecture follow-ups for time and search

Keep rules and session state independent of Panda3D, and reuse existing map, encounter, and action-bar contracts rather than creating parallel systems. Address these seams when the next feature needs them, with focused tests rather than a speculative framework:

- `src/rules/time_rules.py` now holds named time units and advances the clock for movement, search, and rest; turning and encounter choices currently cost no time. Route new timed actions through it.
- Decide whether `data/tables/movement_table.csv` or the rules code is authoritative, and test their agreement. Encounter speeds are recorded in the table but not yet used by executable movement rules.
- Keep camera headings in the UI and facing changes in rules. The legacy room entry uses the map's authored start facing; authored encounter destinations can specify their own facing.
- When a second area or new search target is needed, resolve the map from the session area and share target resolution instead of adding first-room and floor/wall/object special cases. Keep authored definitions separate from mutable discoveries and treasure state.
- Add tests for how discovery chance combines with encounter chance and how search repeat interacts with encounter completion, both now described in `docs/map_object_placement.md`. Decide how to detect mistaken encounter references without breaking the existing reserved-unknown-ID behavior; currently a missing reference can look like an empty search. Extend outcomes beyond encounters only when traps, items, or hidden doors require them.
- Extract the search prompt from `exploration_page.py` if other scenes need the same action-bar choices; clarify cancellation, cleanup, and layout for larger choice sets. Turning or moving currently closes the prompt, and exploration leaves old button template names registered in its loader.

Possible repository interfaces when justified by content or persistence needs:

-   `AreaRepository.get(area_id)`
-   `EncounterRepository.get(encounter_id)`
-   `SceneRepository.get(scene_id)`
-   `GameSaveRepository.save/load(slot)`

## Candidate work after the next slice

These are options, not commitments or prerequisites; choose based on playtest findings.

-    Fix and test atomic container moves, route party changes through `Party.add_member()`/`remove_member()` or remove those unused methods, and reconcile legacy and current inventory item handling.
-    Verify equipment-aware armor and other derived values stay current across equipment changes; the party panel and character sheet now show the values the server computes.
-    Extend the minimal area model with exits, terrain, elevation, doors, and other cell properties only as needed; add durable runtime state for them.
-    Turn the combat test view into a small playable combat slice with movement, attack/defend, damage, victory/defeat, and tests if playtesting justifies it; the current view stores initiative and turn order, renders the map and placement the server sends, and is not wired to authored encounter combat effects, which remain definitions only.
-    Add minimal authored consequences for drama-roll success/failure when a concrete encounter calls for them; completion currently reports a result only. Reuse existing encounter effects where practical, use a non-blocking example such as an optional locked chest, and test both outcomes plus exactly-once behavior without introducing a general quest/check framework.
-    Extend equipment/wealth/shop flow, languages, race/class abilities, and leveling beyond level 1 as needed by playtests
-    Expand executable encounter effects and subtype-specific behavior in the matching `src/rules/encounters/` module only when a concrete story, shop, travel, or skill/check encounter needs them
-    Add save/load for `GameSession`; then add campaign/world progression
-    Add a country/wilderness map using the same area/transition contracts
-    Extend the camp screen (`src/rules/camp_rules.py`) so rest time depends on the healing needed and resting outside `safe_rest` cells risks combat; add town screens and travel procedures
-    Extract a shared character-selection component only if the matte party panel and the paper-page party panel keep drifting; prefer composition and avoid building a UI framework in advance
-    Review the two-way model/rules dependencies and introduce application services where they clarify ownership rather than add indirection.
-    Improve startup paths, asset preparation and shutdown as needed for reliable distribution and testing; preserve selected-character context when navigating from the character sheet to item management.
-    Trigger the authored `chest` synth effect when treasure is opened, if a listen-through finds the treasure jingle alone too thin. Keep further music as short cues rather than looping beds unless playtesting asks for ambience.
-    Place main menu, party assignment, deletion, and Test Pages on the shared 1% content box if playtesting finds leftover SAFE frames cramped or uneven.
-    Hide the empty debug panels outside test mode if they crowd the paper or matte layouts.
-    Close the nested matte character sheet through `CharacterSheet.destroy()` so paper chrome, the fitted party panel, arrow keys, and the debug listener are released.
-    Recheck paper-page scale on 4:3 windows, where the minimum side column forces the sheet to shrink more than on widescreen.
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

-   Visually validate the paper-page chargen, landscape sheet, item/shop layout, selectable party panel, aligned action bar, fitted text, and wounded-HP contrast at supported sizes; retain further adjustments only where playtesting finds problems
-   add character sketches corresponding to races and classes (likely 2d)
