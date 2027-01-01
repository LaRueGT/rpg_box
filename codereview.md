# Summary

Recent refactors split the two largest hubs, unified dice, and put the current screens behind an in-process client/server boundary:

-   **`MasterFSM`** is a small coordinator. Its handlers live in `ui_fsm.py`, `adventure_fsm.py`, and `combat_fsm.py`, and it holds the client connection rather than live game state.
-   **`encounters.py`** is split into definitions, a loader, a dispatcher, and one module per subtype.
-   **`rules/dice.py`** owns all in-game randomness.
-   **`src/protocol/`, `src/server/`, and `src/client/`** carry every current player action. `tests/test_architecture.py` fails if client code imports model, rules, or server code.
-   **`docs/`**, `planning.md`, and this review were refreshed after the AMY synthesizer work. `docs/audio.md` and `docs/synthesizer.md` describe procedural effects, FM patches, MIDI cues, and client playback.

The remaining spaghetti risk is concentrated in a few places:

-   **`Character` / `Inventory`** keep two item types, model→rules imports, and direct list mutation of `party.members`.
-   **First-room identity** is compiled into movement, search, map lookup, and combat placement.
-   **The FSM mixins** still share one object's state, even though adventure routing now lives in `rules/adventure_flow.py`.

A few correctness issues showed up while reading the rules against `docs/`:

-   Prime-requisite XP uses `15 <= score <= 15`, so 13–14 get no +5% bonus.
-   Paladin/Ranger alignment requirements from `docs/classes.txt` are not enforced.
-   Failed container moves, and giving away a container that holds items, still need a correctness review. Failed transfers now restore an item's placement.

# RPG Box code review

Review date: 2027-01-01, refreshed after the AMY synthesizer, MIDI cues, and client audio triggers.

This review covers the Python in `src/` and `tests/`. It judges the code against the goals in `planning.md` and the design notes in `docs/`: one polished short adventure, prove the play loop first, keep content definitions, runtime state, and presentation distinct, and keep rules/model free of Panda3D.

The project is **not** an unmanageable tangle. It has a recognizable layered layout, a growing rules package that can run without the window, data files for the first room and encounters, an XML layout loader that keeps widget trees out of most page classes, a client/server request boundary, and a substantial automated test suite. Splitting the FSM and encounter code removed the two files that every new feature used to pass through. Moving screens onto requests removed the last client shortcuts into live session state. The remaining risk sits in `Character`/`Inventory` and first-room assumptions. Those areas are still readable today. They will become hard to change if combat, a second area, and persistence are added on top of the current shortcuts.

The useful next work is to keep the existing seams honest and to finish the smaller extractions before adding breadth. A general UI rewrite, a content-repository framework, or a page-by-page cleanup campaign would spend effort where the architecture is already good enough.

## Verdict by review goal

Goal

Assessment

Elegance

Mostly good. Newer modules (`world_map.py`, `layout.py`, `viewport.py`, `paper_page.py`, `combat_spawning.py`, `commerce.py`, `dice.py`, `rules/encounters/`, `protocol/`, `server/`, `ui/audio.py`, `tools/sounds/amy_engine.py`) are careful and small. Main-menu and narrative traces now go to the shared debug buffer.

Modularity

The package split is right, and FSM, encounter, and client/server code now follow it. Cross-layer shortcuts still leak inside the server: models call rules, UI pages reach into private viewport fields, and encounter loading happens at import time.

Consistency

Uneven. Some files use dataclasses, type hints, and explicit error types. Nearby files still use mutable bags, substring checks, and compatibility wrappers. Tool paths were relocated without finishing the migration.

Extensibility

Encounter subtypes and effects now have clear extension points. The weakest area is the first-room prototype: movement, search, maps, combat views, and FSM routing all name `first_room`.

Separation of functions

Largely successful. XML owns most widget trees. The server owns adventure, encounter, dice, equipment, commerce, creation, inventory, and test-page setup. Pages render views and send requests. Paper-page scale, party rows, and 1% bounds stay in Python. A few page-lifetime and first-room shortcuts remain.

Ruff currently reports 11 findings: three unused imports in `party.py`, unused imports in `client_support.py` and `test_combat.py`, an ambiguous `l` in texture generation, four late imports in `test_matte_layout.py`, and one test lambda. Those are small. The architectural issues below matter more.

## Intended architecture

`planning.md` asks for three distinct layers:

1.  Content definitions authored as small JSON/CSV files and loaded into typed Python objects.
2.  Runtime state for location, party condition, inventory, flags, opened content, and time.
3.  Presentation: Panda3D nodes, DirectGUI widgets, textures, and input mapping.

The intended combat shape is already drawn in the plan: encounter and session state own the fight, rules mutate combat state, the server validates combat requests, the FSM modules route between screens, and `CombatPage` only renders and sends actions. Character, item, party, and map objects should stay presentation-neutral. Pages should send requests and display the views they receive.

That design is visible in the directory layout:

```text
src/protocol/           requests, views, JSON encoding, connection interface
src/server/             authoritative state, validation, request handlers
src/client/             sign-in, request sending, latest received state
src/model/              domain objects, encounter definitions, map loading
src/rules/              dice, abilities, equipment, adventure, commerce, encounter loading
src/rules/encounters/   behavior for each encounter subtype
src/ui/                 widgets, XML loader, pages, synth cue playback
src/tools/              asset generators, including AMY preset rendering
src/local_game.py       in-process server plus client session
src/master_fsm.py       client connection and startup
src/ui_fsm.py           menus, chargen, test pages
src/adventure_fsm.py    party, inventory, exploration, encounters
src/combat_fsm.py       combat test view
```

`src/model` and `src/rules` do not import Panda3D. Client code does not import model, rules, or server code. Those constraints are intact and are among the project's strongest properties.

## Where the code is in good shape

These parts should be treated as the project's rails. New work should look like them.

**Map loading and validation.** `src/model/world_map.py` is a presentation-neutral, frozen data model with thorough JSON checks: cell IDs, one-based coordinates, shared edges, start position, exterior doors, object filenames, and search discoveries. Runtime code can trust a loaded `WorldMap`.

**XML layout loading.** `src/ui/layout.py` and `docs/data_driven_ui.md` keep widget trees, typed options, named references, callbacks, radio groups, templates, `append_layout()`, `CONTENT_BOUNDS`, and a shared action-bar theme in a restricted schema. Pages pass explicit values and handlers. The loader does not evaluate Python or bind methods by magic. That is the right authoring boundary.

**Reusable UI widgets.** `Viewport3D`, `FittedContentFrame`, `ActionBar`, `PaperPage`, and the hand-drawn check/radio buttons are real components with teardown. Combat and exploration reuse the viewport rather than inventing a second rendering widget. Chargen, the character sheet, and item management reuse `paper_page.xml` for the party and debug column.

**Client/server boundary.** Pages and FSM modules send requests and render views. The server owns the roster, session, drafts, item IDs, and test-page sandbox. Combat placement is computed on the server and sent with `GetCombatView`.

**Focused rules modules.** `ability_rules.py`, `equipment_rules.py`, `commerce.py`, `party_rules.py`, `inventory_rules.py`, `character_creation.py`, `adventure_flow.py`, and `combat_spawning.py` have a clear job. Combat spawning is especially well placed: it computes five-foot squares from the same `WorldMap` boundaries that exploration uses, and it does not pretend to be a combat engine.

**Encounter data and rules.** `data/encounters/encounters.json` and `data/maps/first_room.json` already carry IDs, choices, treasure tables, shop stock, drama-roll specs, and search discoveries. Definitions live in `model/encounter.py`, validation in `rules/encounter_data.py`, and behavior in `rules/encounters/`. Each effect has one owner, and effects are checked and rolled before the session changes. `tests/test_encounter_types.py` fails if a subtype or effect has no home.

**Dice.** `src/rules/dice.py` is the only source of in-game randomness. Gameplay rolls accept an injectable roller, and art and sound variation use a separate generator.

**Tests.** Forty-two modules collect 502 tests. On 2027-01-01 on macOS, all 502 passed. Rules tests generally construct a session, call a function, and assert state. Client/server tests send requests and inspect views. Graphics tests use offscreen ShowBase and check teardown. Layout tests exercise the XML loader, the 1% content box, and paper-page placement. Synth tests cover presets, MIDI round-trips, audible stereo renders, and the rule that note-offs skip synths that were never created. Coverage is stronger for maps, encounters, commerce, search, the request boundary, and viewport lifetime than for class-table correctness, nested sheet teardown, or a documented listen-through.

**Planning honesty.** `planning.md` already records the important unfinished work: inventory container-move correctness, first-room special cases, time-cost policy, unused encounter effects, nested sheet teardown, sheet-to-items character context, and the absence of disk saves. This review agrees with that list and adds the code-level reasons those items keep recurring.

## Spaghetti assessment

Spaghetti here means hidden coupling, duplicated control flow, and hubs that accumulate unrelated responsibilities. By that measure the project is in an early-warning stage.

### Healthy seams

-   Pages send named messenger events; the FSM changes state.
-   Pages and FSM handlers send requests through `GameClient` and render the returned views.
-   FSM handlers are grouped by concern. The master FSM holds the client connection.
-   Adventure movement, search, and resume routing live in `rules/adventure.py` and `rules/adventure_flow.py`.
-   `rules/encounter_rules.py` dispatches to the subtype modules in `rules/encounters/`, which update `GameSession`.
-   Equipment, inventory, party, and creation rules live on the server and reject invalid requests.
-   XML layouts describe most DirectGUI trees, and paper pages append shared chrome through `append_layout()`.

### Tangled seams

**The FSM is split by file but remains one object.** `MasterFSM` inherits `UiFsm`, `AdventureFsm`, and `CombatFsm`, so every handler still shares one namespace. The mixins reach across each other: `adventure_fsm.py` uses `handle_party_done` and `main_item_management` from `ui_fsm.py` and `handle_combat_test_requested` from `combat_fsm.py`; `ui_fsm.py` uses `main_begin_adventuring` and writes `_combat_return_state`; `combat_fsm.py` calls `return_to_test_pages`. This is acceptable at the current size. Keep cross-mixin calls few and obvious as combat grows.

**Adventure routing now lives in rules, and the FSM maps phases to screens.** `adventure_flow.begin()`, `choose_encounter_option()`, `finish_distribution()`, and `resume()` decide what happens after an action. `adventure_state()` maps the server's phase to a screen. `adventure_fsm.py` still hosts the drama-roll modal. A flag-dependent ending or a combat handoff should extend `resume()` and the phase map rather than add branches in the FSM.

**`GameSession` is a broad record.** It holds party, location, flags, encounters, treasure, shop state, drama-roll results, and the clock. That is acceptable for one in-memory adventure. `shop_states` and `drama_roll_result` are now typed. The session has no methods of its own beyond the time display, and callers mutate it freely.

**`Character` is a mutable attribute bag that imports rules on demand.** Derived values (`armor_class`, `encumbrance`, `movement_rate`, `carrying_capacity`) live on the model and call into rules. `add_item()` still accepts both modern `Item` objects and legacy name/quantity tuples. Chargen, tests, and the FSM all write fields directly. There is no single construction path that leaves a character valid.

**Inventory has two representations and a two-way dependency with rules.** `Inventory` stores `Item` objects, equipment slots, container contents, and hand occupancy, then imports encumbrance rules to reject overweight adds. `Character.add_item()` can still append an `InventoryItem` from `encumbrance_rules`. Gold lives on the character, not in the inventory, and encumbrance adds it later. `Party.add_member()` / `remove_member()` exist, while production and tests also assign or append `party.members` directly.

**Adventure flow has two doors in and two doors out.** Normal play uses the authored `entrance_door` and `room_exit` encounters. `adventure.apply_choice()` still implements a legacy enter-room and first-exit path on the server, which Test Pages and doorways without an encounter still reach. `planning.md` already notes that re-entry starts at the entrance destination rather than resuming the prior room position.

**First-room identity is compiled into the rules.** `adventure.FIRST_ROOM_MAP` is loaded at import. `map_for_session()` is the lookup the server uses, and it currently returns that one map. Movement, search, turning, and combat placement still assume it. A second area cannot reuse the current functions without another round of conditionals.

**Presentation helpers live in the wrong files.** `RoomViewportMixin` and the stone shader sit in `exploration_page.py`, then `CombatPage` imports them. Signpost definitions now live in `rules/signposts.py` and are sent with the map view. The drama-roll dialog is an entirely code-built modal while neighboring pages are XML-backed.

**Item management is three screens in one class.** `ItemManagement` handles the test shop, treasure distribution, and adventure shops. The page now renders the server's `InventoryView` and sends item requests. The three modes still share one class, which is acceptable at the current size. Character selection moved to the paper-page party list; Give still uses on-page recipient buttons.

**Party panels are duplicated.** Matte/camp/exploration and the paper pages each build a selectable or summary party list, wounded-HP colors, and a test-mode debug panel. The behavior is close, and the implementations are separate. Share a component only if the two panels keep drifting.

**Test-page setup lives on the server.** `ENABLE_TEST_PAGES` is currently `True`. The client asks the server to prepare a disposable sandbox and restore it afterward. That isolation is useful. The fixture factory in `src/server/test_fixtures.py` is still a second character-setup path that production chargen does not use.

These issues are still local enough to fix. They become spaghetti if the next agents keep adding branches to the same files.

## Cross-cutting findings

### 1. Keep rules and models one-way

`Character`, `Item`, and `Inventory` import rules from inside methods to avoid circular imports. `encumbrance_rules.py` imports `Inventory`. `Item.total_weight` calls `total_encumbrance`. The plan already flags this two-way dependency. The cleaner direction is:

-   Models store data and simple invariants (quantity, slot occupancy, container membership).
-   Rules compute weight, capacity, AC, movement, and whether an add/transfer is legal.
-   Pages and session commands call rules, then mutate through one inventory API.

Capacity checks belong in equipment/encumbrance rules. `Inventory.add()` currently mutates, measures, and rolls back. That is hard to keep atomic once containers, equipped items, and gold are all involved.

### 2. Keep adventure routing in rules

Adventure routing now lives in `rules/adventure_flow.py`, and the FSM maps the returned phase to a screen. Keep new endings and combat handoffs on that path. Drama-roll presentation can stay in `adventure_fsm.py`.

Test-page session setup now lives in `src/server/test_fixtures.py`. Keep the remaining fixture path aligned with production chargen when character validity is tightened.

### 3. Give `Character` one valid shape

Character creation is now a server-held `CharacterDraft`. The server rolls, validates, and finishes the character, including THAC0, attack table, HP, saves, and XP. Incomplete characters still travel through party assignment, sheets, and test pages, which is why the test fixtures complete sample characters.

Needed improvements, in order:

1.  A factory or chargen command that produces a complete level-1 character for tests and fixtures.
2.  Class-based THAC0 instead of the `Character` default of 19.
3.  Alignment requirements for Paladin (Lawful) and Ranger (Lawful or Neutral), which `docs/classes.txt` lists and `pcclass.meets_requirements()` currently skips.
4.  Prime-requisite XP factors that actually cover 13–15. The current tables use `1.05 if 15 <= score <= 15`, so 13 and 14 receive no bonus. `docs/classes.txt` says 13–15 is +5%.
5.  Exact prime-requisite checks. `is_prime_requisite()` uses `stat in 'dexterity'`, which is a substring test.

`Race.Duegar` is also misspelled relative to `docs/races.txt` (`Duergar`). Tests and UI will keep the typo until it is fixed deliberately.

### 4. Collapse inventory onto `Item`

`InventoryItem` and `Character.add_item()` exist so older tests and setup code can add named goods. The live game uses `Item`. Keep one type. After that, `encumbrance_rules` can stop accepting strings, mappings, and duck-typed objects.

Also finish the inventory operations the plan already names: atomic container moves and giving away a container that holds items. `transfer_item()` now restores the source placement on failure. `move_to_container()` still needs a correctness review.

### 5. Make area lookup session-driven

`map_for_session()` now exists and is the lookup the server uses for maps, combat views, and camp. Movement, search, and turning still load `FIRST_ROOM_MAP` through that helper's current first-room check. Before a second room exists, route every remaining map use through the same registry. `FIRST_ROOM_MAP` can remain the first entry.

### 6. Finish tightening encounter loading

Encounter loading and execution are now separate. Three smaller gaps remain:

-   `ENCOUNTERS` and `TREASURE_TABLES` still load at import. Tests share those globals and patch them with `monkeypatch.setitem`, and the startup path is implicit. Load them explicitly when a second content file or save/load makes that worthwhile.
-   Unknown map encounter IDs do nothing, and teleport destinations are not checked against map data. The reserved-ID behavior is documented. As content grows, a startup check or a test that authored IDs and destinations exist would catch mistakes without changing the runtime rule.
-   Unsupported effects load successfully and raise `NotImplementedError` only when chosen. `adventure_fsm.py` does not handle that error. Rejecting them at load time, or in a content test, would surface the problem earlier.

Most subtype modules only forward to `shared.py`. That is cheap scaffolding; leave it until a subtype needs its own behavior.

### 7. Standardize page lifetime

Newer pages (`ExplorationPage`, `CombatPage`, `MatteMenu`, `TestPagesPage`, chargen, character sheet, and item management) implement `destroy()`. Chargen, the sheet, and items are stored on the FSM and call `destroy()` on exit, which releases paper-page debug listeners and the fitted party panel. Party assignment and delete are still discarded after creation, so their `DirectObject` bindings remain easier to leak.

The nested matte character sheet is the remaining lifetime hole. `_view_member()` hides the matte widgets and creates a `CharacterSheet`, which now also builds paper-page party and debug chrome on `base_frame`. `_close_character_sheet()` destroys only `page_frame` and `button_frame`. That leaves the nested party panel, debug panel, fitted-content task, arrow-key bindings, and debug listener behind. Matte `destroy()` also skips `CharacterSheet.destroy()` if a sheet is open.

Give every page the same lifetime: create, display, destroy. Store the active page on the FSM. `ui.clear_gui()` can remain the last visual reset after the page has released its own widgets, tasks, and input.

`GuiRoot.clear_gui()` only removes children of `base_frame`. Viewport buffers, fit tasks, and messenger bindings are page-owned and must be destroyed explicitly. Combat and exploration do this. Party assignment, delete, and the nested sheet should follow the same pattern before more modal screens are added.

### 8. Centralize time

Dice are unified. One small inconsistency remains around saving throws: `combat_rules.roll_saving_throw()` raises when a character has no target, while `encounters/trap.py` falls back to 20. Settle on one policy before combat uses both.

Time is advanced in two places: movement uses party speed, search adds 600 seconds. Turning and encounter choices cost nothing. `planning.md` already asks for named time units and one advancement policy before more timed actions appear. Do that before combat rounds start touching `elapsed_seconds`.

### 9. Finish the tools layout

Most generators now live under `src/tools/tex`, `src/tools/drawings`, and `src/tools/sounds`. The relocated files exist, and thin compatibility wrappers remain at the old import paths. The migration is incomplete:

-   `src/tools/generate_drawings.py` was never moved.
-   `src/tools/generate_drama_dice.py` still sits at the tools root and is the largest Python file in the project (842 lines).
-   Wrappers re-export with `import *`.
-   The FSM modules, exploration page, and Test Pages still import through the wrappers. Each wrapper repeats the default output directory of the module it wraps.
-   `tools.generate_sounds.generate_sounds()` drops the `missing_only` argument that `tools.sounds.generate_sounds.generate_sounds()` supports. Test Pages regenerates sounds through the wrapper; `GuiRoot` imports the relocated module.
-   `tools.generate_synth.generate_synth()` does pass `missing_only` through, which is the better wrapper contract.
-   `generate_synth.py` authors the current scores in Python and writes MIDI from them. That is convenient for regeneration, and it also means the committed `.mid` files and the Python scores can drift if one is edited alone.

Pick one public import path, keep generators in the subpackages, and give every generator the same `output_dir` / `missing_only` contract.

### 10. Treat documentation drift as a code-quality issue

The drift found in earlier reviews has been corrected:

Document

What was reconciled

`readme.md`

Encounters execute; the map description, controls, and project layout match the game.

`docs/encounters.md`

Trap behavior, triggers, retained treasure, unsupported effects, drama rolls, and authored content.

`docs/map_object_placement.md`

Searchable objects and how search discoveries work.

`docs/encounter_signposts.md`

The signpost model exists; which encounters can have signs.

`docs/drama_dice_assets.md`

The dialog is implemented and uses the 2D images.

`docs/data_driven_ui.md`

`<defaults>`, the combat page layout, code-built UI, `CONTENT_BOUNDS`, `append_layout()`, and the shared paper-page chrome.

`planning.md`

Current test results, paper-page layout, 1% remaining-page frames, sheet-to-items selection, synth music, and completed roadmap work.

`readme.md`

Project layout, AMY install note, debug-panel screens, and links to the audio docs.

`docs/client_server.md`

The request boundary, sign-in, inventory IDs, creation drafts, encounter subtype on the client view, combat test requests, and test-page sandbox.

`docs/combat.md`

The current test fight: session state, initiative, turn advancement, and what is still unimplemented.

`docs/audio.md` and `docs/synthesizer.md`

Procedural WAVs, AMY FM presets, MIDI cues, live versus fallback playback, and when each cue plays.

`docs/encounters.md` and `docs/dice.md`

Encounter subtype on the client view, and the split between gameplay dice and authored synth cues.

`docs/classes.txt` and `docs/races.txt` are design references. Where the code disagrees with them, as with XP bonuses and alignment requirements, fix the code. The race level limits and the Knight's liege alignment are not implemented.

When a rule changes, update the matching doc in the same change.

## Module notes

### Application entry and navigation

**`src/rpg_box.py`**  
Tiny ShowBase launcher. It loads `config/conf.prc` by relative path, so the process cwd matters. Fine as a launcher if it stays this small.

**`src/local_game.py`**  
The only module that joins client and server. It creates the in-process server and the session the FSM signs in to. Keep live session access here for trusted host and test setup.

**`src/protocol/`, `src/server/`, `src/client/`**  
The request boundary. Protocol dataclasses round-trip through a strict JSON codec. The server owns roster, session, drafts, and object IDs. The client stores the latest state and never imports model or rules.

**`src/master_fsm.py`**  
Combines the three mixins, holds the client connection, and signs in. It no longer exposes live `character_list`, `adventure_party`, or `game_session`.

**`src/ui_fsm.py`**  
Menus, chargen handoff, sign-in, and the test-page workflow. Panda FSM naming (`enterMain`, `exitCover`) is required and well understood. Test-page selection sends `PrepareTestPage`; restore sends `RestoreTestSandbox`. Chargen is stored and destroyed on exit. `handle_main_done` listens for a `main_finished` event that no page sends.

**`src/adventure_fsm.py`**  
Adventure, party, and inventory screens. Handlers send requests and follow `adventure_state()`. Direct mutation of `page._modal_active` and the hard-coded `stone_doorway.png` check remain. Character sheet and item pages are stored and destroyed on exit. Party assignment and delete are still discarded after creation.

**`src/combat_fsm.py`**  
A small home for the combat screen's lifetime and return path. The page receives the client and fetches `GetCombatView`. Leaving the view sends `EndCombat` and stops music. Keep combat rules out of it. The module docstring still says combat rules are not implemented; initiative and turn order now are.

### Model

**`src/model/alignment.py`, `race.py`, `pcclass.py`**  
Simple enums plus chargen tables. `pcclass.py` mixes data and requirement logic, uses lambdas for class checks, and repeats the prime-requisite bands for every class. Alignment and XP bugs noted above belong here. `get_hit_die()` ignores level.

**`src/model/character.py`**  
Readable, but it is the old style of the project: untyped attributes, deferred imports, and rules accessed as properties. `model` is a presentation string for a 3D token, which is reasonable if the UI is the only consumer.

**`src/model/item.py`**  
A solid dataclass. `eq=False` is the right choice for inventory identity. Weight still delegates to rules.

**`src/model/inventory.py`**  
The real inventory model. Container, hands, and equipment tracking belong here. Capacity enforcement and rollback do not. `append()` remains as a compatibility alias.

**`src/model/party.py`**  
Small and unused imports remain. Direct list mutation by callers makes `add_member()` ceremonial.

**`src/model/game_session.py`**  
The right object, now fully typed. Time display assumes a noon start. `treasure_contents` and `pending_treasure` deliberately share one list, so a future save format must preserve that link. `combat` now holds the test fight's `CombatState`.

**`src/model/encounter.py`, `shop.py`, `saving_throw.py`, `combat.py`**  
Encounter, shop, and saving-throw definitions are frozen and presentation-neutral. `Encounter.scene()` documents its mapping, though scenes remain plain dictionaries shared with `adventure.py` and the pages. `CombatState` is the mutable test-fight record on the session: combatants, squares, initiative, turn order, and log.

**`src/model/world_map.py`**  
Best model file in the project. `event_ids` are parsed and unused at runtime; leave them inert until a real event needs them. The module-level `FIRST_ROOM_MAP_PATH` is a prototype convenience that should become one entry in an area table.

### Rules

**`src/rules/ability_rules.py`**  
Clear tables and aliases. Good candidate for the style other rules should follow.

**`src/rules/character_creation.py`**  
A `CharacterDraft` that advances one validated step at a time. The server holds the draft; the page renders the `CreationView`. Keep display formatting on the client.

**`src/rules/combat_rules.py`**  
THAC0 and saving-throw tables are data-heavy but localized. `roll_saving_throw()` and encounter traps both use `dice.roll_save` but disagree on missing targets. The file now also starts the test fight, rolls individual initiative, and advances turns. Keep later attack resolution here rather than in the page. `GetCombatView` currently starts a fight as a side effect of fetching the view. A dedicated start request would keep reads read-only.

**`src/rules/combat_spawning.py`**  
Focused and testable. Formation search is intricate, which is acceptable for geometry. Keep it free of tokens, cameras, and encounter IDs.

**`src/rules/leveling_rules.py`**  
Saving-throw updates and HP rolling are in the right place. They mutate the character, which is consistent with the current model style. Multiclass HP averaging is documented in comments.

**`src/rules/equipment_rules.py`**  
Equip/unequip/AC are clear. Armor class is looked up by item name (`leather`, `chainmail`, `plate mail`) with a `BASE_AC` fallback. Name-based tables will break as soon as two items share a display name; item IDs or explicit AC fields would age better. `transfer_item()` now restores placement on failure.

**`src/rules/encumbrance_rules.py`**  
The miscellaneous-item allowance is implemented and tested. The weight table duplicates CSV data under `data/tables/`. The plan already asks which source is authoritative. Supporting many item shapes is the main source of complexity.

**`src/rules/commerce.py`**  
Shop buy/sell/appraise and gold pooling are among the cleaner rule modules. `buy()` rolls gold back if inventory add fails. `sell()` checks remaining capacity after the hypothetical sale. Gold weighing one coin per piece is stated and used by encumbrance.

**`src/rules/party_rules.py`**  
Party assignment and deletion live here. The server looks characters up by ID and calls these functions. Deletion of party members is refused.

**`src/rules/inventory_rules.py` and `src/rules/adventure_flow.py`**  
Inventory actions and adventure resume routing. Handlers call these modules; pages do not.

**`src/rules/adventure.py`**  
The exploration command module. Result objects are clear. Every function still assumes the first room through `map_for_session()`, and `apply_choice()` is a legacy door beside the encounter teleports. Search spends time even when nothing is found, which is documented. Map lookup and time policy are the next extensions this file needs.

**`src/rules/encounter_data.py`**  
Strict validation with clear errors. It is the largest rules file, which is reasonable for a schema loader.

**`src/rules/encounter_rules.py` and `src/rules/encounters/`**  
A thin dispatcher over per-subtype modules. `shared.py` reaches the effect owners through a deferred import to avoid a cycle. `trap.enter` repeats the saving-throw call that `shared.enter` makes. Entry damage is written to HP immediately and reported as a string on the session. Drama-roll success/failure currently produces a report and no authored consequence, as the plan says.

**`src/rules/dice.py`**  
Complete and well tested. New mechanics belong here.

### UI infrastructure

**`src/ui/gui.py`**  
The shared theme, action bar, fitted content frame, 1% content box, debug buffer, and sound reload belong together. `screen_margin()`, `content_bounds()`, and `action_bar_pos()` are the geometry other pages should reuse. `FittedContentFrame` runs a per-frame task, which is justified for responsive text. `Gui = GuiRoot` is an alias. Sound and synth generation at UI construction couples presentation startup to asset tools; that is acceptable if generators stay idempotent. `GameAudio` is created here and owns live AMY playback. `make_button()` and `make_button_row()` repeat styling that now lives in `action_bar_theme.xml`.

**`src/ui/audio.py`**  
Client-owned cue playback. It loads presets and `cues.json`, starts AMY when live audio is allowed, falls back to rendered WAVs, and maps encounter subtype and screen changes onto short cues. Keep AMY and MIDI scheduling here or in the synth tools, not on the server. Combat currently plays only the opening jingle.

**`src/ui/layout.py`**  
Well-scoped. Error messages are specific. Templates, radio groups, `<defaults>`, `<add>`, and `append_layout()` cover current pages, including shared paper chrome. Keep resisting expressions and loops in XML.

**`src/ui/viewport.py`**  
Owns buffer, camera, texture card, resize, and destroy. Exploration and combat still read private fields (`_buffer`, `_camera`, `_art_card`) through `RoomViewportMixin`. Public accessors would keep the widget boundary intact.

**`src/ui/drama_roll_dialog.py`**  
Self-contained modal. It generates missing dice assets on open, shows atlas faces, and retains a result until Continue. It is code-built rather than XML-backed, which is reasonable for a modal, but its `FACE_LABELS` copy the generator's face order, and it is the only screen that knows dice-face UV layout. Extract face/UV helpers if a second consumer shows up.

### Pages

**`cover_page.py`, `main_menu_page.py`, `party_assign_page.py`, `delete_character_page.py`**  
Small XML pages. Cover uses the 1% `CONTENT_BOUNDS` frame. Main menu writes button traces to the shared debug buffer and still has stub Modify/Load/Save handlers. Cover quit still calls `sys.exit(0)` from the page. Play on the cover signs in through the FSM. Party assignment and delete keep `SAFE` frames and have no `destroy()` method. Party assignment keeps its selection locally and submits `AssignParty`. Delete keeps selection in the page, which is fine for a one-shot screen.

**`paper_page.py`**  
Shared paper-page mixin. It scales the SAFE sheet onto the 1% content box, appends `paper_page.xml`, and fills the party and debug panels. Chargen uses the summary list; sheet and items use the selectable list. Fake layout loaders without `append_layout()` skip the chrome, which is why the item-page unit tests never see it.

**`chargen_page.py`**  
A view over the server's creation draft. It sends choice, roll, and finish requests and renders `CreationView`, including which options are enabled and whether Next can continue. XP-factor colors stay on the page. Page 2 continues the same draft. Both pages use paper-page chrome with a read-only party summary. `destroy()` releases the refresh task and debug listener.

**`character_sheet_page.py`**  
XML layout, fitted text, and wound colors are in good shape. The page fetches `GetCharacterSheets` and displays the server's derived values, including saves. Rendering no longer mutates the character. The paper-page party list selects the character. Manage Items still sends `item_management_requested` with no selected id.

**`item_management_page.py`**  
Renders the server's `InventoryView` for manage, test-shop, treasure, and shop modes, and sends item requests by ID. The paper-page party list selects the current character. Give still has on-page recipient buttons. The three modes still share one class.

**`matte_menu_page.py`**  
The shared adventure chrome: party list, status, story, art, choices, debug. It is large because it owns party selection, nested character-sheet display, and template refresh. Nested sheet teardown still destroys frames by attribute rather than `CharacterSheet.destroy()`, which now also needs to release paper chrome. `_modal_active` is a private flag poked by `adventure_fsm.py`.

**`exploration_page.py`**  
Inherits `MatteMenu` and mixes in room rendering. Inheritance reuses party/status/story, and it also couples exploration to matte internals. The mixin builds the scene from the map view the server sends, including shader, lighting, objects, and signposts. Movement sends `MoveForward` and plays footsteps. Authored door encounters take priority, and a local exit prompt remains for doorways without one. Rebuilding the action bar for search leaves old template names in the loader. Keep one exit path.

**`combat_page.py`**  
A test-view page. Camera framing, cutaways, layout math, token placement, and turn presentation keep it among the larger pages. It renders the map, combatants, and turn order from `GetCombatView`. **Act** completes the current turn and plays the `hit` synth cue. Combat rules must not grow inside this file. Movement and attacks should stay on the session's combat state.

**`slideshow.py`, `narrative_page.py`**  
Task-loop pages. Intro fills the 1% content frame. Narrative stretches art and scrollable text into that box with a 1% gap and writes load traces to the debug buffer. Commented debug loads remain. They are isolated from the adventure loop. Leave them unless intro/demo becomes a priority.

**`test_pages_page.py`**  
Useful developer surface. Asset regeneration belongs here. It currently knows output directories and filename patterns for sounds, synth fallbacks, textures, and UI art; those details should stay in the generators.

### Tools

**`src/tools/tex/*`, `drawings/*`, `sounds/*`**  
The actual generators are straightforward Pillow/NumPy scripts, plus the AMY MIDI writer and offline renderer. Texture generation depends on Panda `Filename` for normal maps. Procedural sound generation is deterministic. Synth renders depend on AMY and should stay out of rules tests that do not need audio.

**Compatibility wrappers**  
Useful during a move, costly if they stay forever. See the tools-layout finding above.

**`src/tools/generate_drama_dice.py`**  
A complete asset pipeline: icons, face atlases, roll-face sheets, coin reliefs, and `.egg` models. It is long because the geometry is real, and it is internally organized. Keep it as a tool. Do not let page code grow a second dice renderer; the dialog already consumes these outputs.

**`src/tools/generate_drawings.py`**  
Still at the tools root and still the implementation, unlike the relocated generators.

### Tests

The suite is a project asset. Forty-two modules cover rules, data validation, layouts, paper-page geometry, viewports, generated assets, synth cues, the request boundary, and page flows. Patterns to keep:

-   Deterministic dice via injected rollers or a replaced `dice.default_roll_die`
-   Structural tests that keep randomness in `dice.py` and give every encounter subtype and effect an owner
-   Architecture tests that keep client and server imports apart
-   Offscreen ShowBase with explicit `destroy()`
-   Rules tests that do not open a window
-   `tests/client_support.py` as the shared way to sign in and build a party behind a real server

Patterns to tighten:

-   `tests/test_item_management_page.py` uses a fake layout loader and widget stubs. That keeps the test fast, and it also means the real XML page can drift from the fake. The fake has no `append_layout()`, so those tests skip paper-page chrome. Real placement is covered in `tests/test_chargen_layout.py`.
-   Several graphics tests inspect private page fields and node names such as `boundary-*`. That is acceptable for a renderer, and it makes scene-graph renames expensive.
-   There is no `tests/conftest.py`; each graphics test repeats ShowBase setup.
-   Pre-commit is configured with an empty `repos` list, and Ruff is a dependency without a `[tool.ruff]` policy. Lint is available and unused as a gate.

Character-creation draft steps are now tested through the server. Prime-requisite tables and class alignment requirements remain thinly tested compared with encounters and inventory. Those gaps match the bugs listed above.

## Consistency issues worth fixing while nearby

These are smaller than the structural items, and they are cheap if done during related work:

-   Main-menu and narrative debug traces already append to the shared UI debug buffer.
-   Use `Party.add_member()` / `remove_member()` everywhere, or delete the methods and document list ownership.
-   Stop pages from reading `viewport._buffer` and similar private attributes.
-   Consider a typed scene object shared by `Encounter.scene()`, `adventure.scene_for_session()`, and the pages.
-   Give party assignment and delete the same `destroy()` contract as chargen, sheet, items, exploration, and combat.
-   Close the nested matte sheet through `CharacterSheet.destroy()`.
-   Pass the selected character from the sheet into item management.
-   Hide the empty debug panels when `test_mode` is off.
-   Align path helpers. Pages compute project root with `parents[3]`; `gui.asset_path()` already exists.
-   Keep `ENABLE_TEST_PAGES` off for ordinary play once the intro path is the default again. The flag is currently on.
-   Give the huge malformed-request fixture a short pytest id so Windows can collect and run it.

## Recommended order of work

This follows `planning.md`: validate the current loop, then harden demonstrated failures, then add the next slice. The review adds only the structural work needed to keep later slices from thickening the hubs.

Done since the first review: docs reconciled with current behavior, the FSM split by concern, encounter loading split from runtime, dice unified, adventure routing moved to rules, session map lookup introduced, the current screens converted to the client/server boundary, chargen/sheet/items moved onto the shared paper-page layout with stored `destroy()` on the FSM, session combat state with initiative and turn order, and short AMY music cues added on the client.

1.  **Play, look, and listen through the current room**, as the plan asks. Record inventory, shop, trap, treasure, door, resume, paper-page, nested-sheet, and audio failures before a broader UI rewrite. Close the nested matte sheet through `CharacterSheet.destroy()` if that leak shows up in the visual pass. Confirm the combat jingle does not loop and that the shell stays free of AMY synth-not-defined messages.
2.  **Fix demonstrated correctness bugs** that the plan and this review both name: container moves, class tables, and any playtest blockers.
3.  **Keep new endings and combat handoffs on `adventure_flow.resume()`**, and keep `adventure_fsm.py` as the page switcher.
4.  **Finish routing map use through `map_for_session()`** and collapse inventory onto one type before a second room is added.
5.  **Continue combat from the current test fight**: start it from `rules/encounters/combat.py`, add a combat phase, then implement movement and attacks. Do not grow rules inside the combat page.
6.  **Load encounter data explicitly** and check cross-references when content grows or saves need it.
7.  **Add save/load** only after session fields and inventory identity are stable enough to serialize.

Avoid, unless a concrete failure demands them:

-   A second layout framework or visual editor
-   Generic repositories before persistence or a second area needs them
-   A page-inheritance cleanup of matte/exploration for its own sake
-   Rewriting the drama-dice generator or stone shader for style

## File-level summary

File

Lines

Role

Review note

`src/tools/generate_drama_dice.py`

842

Dice asset pipeline

Keep as a tool; already cohesive.

`src/ui/pages/exploration_page.py`

553

Room view + scene mixin

Move mixin/shader to a scene module; render the map view the server sends. Paper pages are a separate chrome path.

`src/ui/pages/combat_page.py`

952

Combat test presentation

Keep rendering the server's combat view. The file has grown with camera, grid, cutaway, and turn-presentation work.

`src/ui/pages/chargen_page.py`

401

Character creation UI

Keep as a view over the server draft; paper-page chrome is shared.

`src/ui/pages/matte_menu_page.py`

588

Adventure chrome

Shared and useful; formalize sheet overlay teardown through `CharacterSheet.destroy()`.

`src/ui/gui.py`

564

Theme, 1% geometry, shared widgets, debug buffer, audio entry points

Keep; drop styling duplicated from the XML theme. Cue playback belongs in `ui/audio.py`.

`src/ui_fsm.py`

275

Menus, chargen flow, test pages

Keep fixtures on the server. Chargen is stored and destroyed.

`src/rules/encounter_data.py`

383

Load and validate encounters

Keep; load explicitly later.

`src/ui/pages/item_management_page.py`

351

Items, treasure, shops

Keep as a view over `InventoryView`; party selection is on the paper page.

`src/ui/layout.py`

416

XML DirectGUI loader

Keep as the UI authoring boundary, including `append_layout()`.

`src/adventure_fsm.py`

350

Adventure and party screens

Follow the phase the server reports. Sheet and items are stored and destroyed.

`src/model/world_map.py`

314

Map model and loader

Keep; generalize path lookup later.

`src/model/pcclass.py`

252

Class tables and requirements

Data-heavy; fix XP/alignment/prime-req checks.

`src/rules/combat_spawning.py`

271

Tactical placement

Keep independent of combat rules.

`src/ui/pages/character_sheet_page.py`

241

Character sheet

Keep rendering the fetched sheet view; selection is on the paper-page party list.

`src/ui/pages/paper_page.py`

326

Shared paper, party, and debug chrome

Keep as the paper-page mixin. Share a party-panel helper with matte only if the two lists drift.

`src/rules/adventure.py`

234

Exploration commands

Finish routing map use through `map_for_session()`; one door path.

`src/rules/dice.py`

177

Dice and randomness

Keep as the only random source.

`src/model/encounter.py`

201

Encounter definitions

Keep presentation-neutral.

`src/ui/drama_roll_dialog.py`

200

Drama-roll modal

Fine as a modal; keep roll rules outside.

`src/ui/viewport.py`

190

3D UI viewport

Keep; expose camera/buffer cleanly.

`src/rules/encumbrance_rules.py`

188

Weight and movement

Collapse item shapes; pick table authority.

`src/rules/ability_rules.py`

167

Ability modifiers

Keep as the rules style guide.

`src/rules/combat_rules.py`

329

THAC0, saves, initiative, and test-fight turns

Reuse for combat; align missing-save policy.

`src/rules/commerce.py`

133

Gold and shops

Keep; good transaction style.

`src/rules/encounter_rules.py`

48

Encounter dispatch

Keep thin.

`src/master_fsm.py`

69

Client connection and startup

Keep small; do not restore live-state accessors.

`src/combat_fsm.py`

45

Combat screen lifetime

Keep rules out. Entry plays the combat jingle; exit ends combat and stops music.

`src/rules/encounters/` (9 files)

451

Subtype behavior and effects

Keep; fill in subtypes as content needs them.

`src/ui/audio.py`

227

Client synth cue playback

Keep as the only live AMY player.

`src/tools/sounds/generate_synth.py`

378

MIDI scores and WAV fallbacks

Keep as a tool. Prefer one source of truth for scores versus committed MIDI.

`src/tools/sounds/amy_engine.py`

254

AMY start, presets, offline render

Keep process-global AMY state confined here.

Remaining pages, model, rules, tools, tests

—

Supporting code

Mostly sized well; finish migrations and lifetime contracts.

## Closing judgment

The project has a workable architecture, and the recent refactors show it can be kept that way. The XML loader, map validator, commerce rules, dice module, encounter modules, combat placement and initiative, synth playback, client/server boundary, and Panda-free rules layer give new features clear places to go. Inventory dual-representation and first-room hardcoding are the places where new work currently takes the shortest path and leaves a longer path for the next change.

Keep new features on the existing rails: data in JSON, state on the session, decisions in rules, requests across the client/server boundary, widgets in XML/pages, navigation in the FSM modules, and music on the client. When a change needs another `if area_id == FIRST_ROOM_ID`, that is the signal to extend the shared lookup instead of adding another special case. When a change wants the server to play a sound, send a view field the client can interpret instead.