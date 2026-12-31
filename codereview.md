# Summary

Recent refactors split the two largest hubs and unified dice:

-   **`MasterFSM`** is now a 45-line coordinator. Its handlers moved into `ui_fsm.py`, `adventure_fsm.py`, and `combat_fsm.py`.
-   **`encounters.py`** is now split into definitions, a loader, a dispatcher, and one module per subtype.
-   **`rules/dice.py`** owns all in-game randomness.
-   **`docs/`** and `readme.md` have been reconciled with current behavior.

The remaining spaghetti risk is concentrated in a few places:

-   **`Character` / `Inventory`** keep two item types, model→rules imports, and direct list mutation of `party.members`.
-   **First-room identity** is compiled into movement, search, rendering, combat, and FSM routing.
-   **`adventure_fsm.py`** still repeats routing decisions, and the FSM mixins share one object's state.
-   **`ui_fsm.py`** still carries test-session fixtures beside menu navigation.

A few correctness issues showed up while reading the rules against `docs/`:

-   Prime-requisite XP uses `15 <= score <= 15`, so 13–14 get no +5% bonus.
-   Paladin/Ranger alignment requirements from `docs/classes.txt` are not enforced.
-   Chargen Next is available before the first page is complete, and the character sheet still recalculates saves while rendering.
-   Failed inventory transfers and container moves can lose an item's equipment or container placement.

# RPG Box code review

Review date: 2026-12-30, refreshed after the FSM, encounter, and dice refactors (commit `da490fd`).

This review covers the Python in `src/` and `tests/`. It judges the code against the goals in `planning.md` and the design notes in `docs/`: one polished short adventure, prove the play loop first, keep content definitions, runtime state, and presentation distinct, and keep rules/model free of Panda3D.

The project is **not** an unmanageable tangle. It has a recognizable layered layout, a growing rules package that can run without the window, data files for the first room and encounters, an XML layout loader that keeps widget trees out of most page classes, and a substantial automated test suite. Splitting the FSM and encounter code removed the two files that every new feature used to pass through. The remaining risk sits in `Character`/`Inventory`, first-room assumptions, and the routing left in `adventure_fsm.py`. Those areas are still readable today. They will become hard to change if combat, a second area, and persistence are added on top of the current shortcuts.

The useful next work is to keep the existing seams honest and to finish the smaller extractions before adding breadth. A general UI rewrite, a content-repository framework, or a page-by-page cleanup campaign would spend effort where the architecture is already good enough.

## Verdict by review goal

| Goal | Assessment |
| --- | --- |
| Elegance | Mostly good. Newer modules (`world_map.py`, `layout.py`, `viewport.py`, `combat_spawning.py`, `commerce.py`, `dice.py`, `rules/encounters/`) are careful and small. Older character-creation and menu code carries leftover naming and print statements, and adventure routing keeps special cases. |
| Modularity | The package split is right, and FSM and encounter code now follow it. Cross-layer shortcuts still leak: models call rules, rules format Panda color tags, UI pages reach into private viewport fields, and encounter loading happens at import time. |
| Consistency | Uneven. Some files use dataclasses, type hints, and explicit error types. Nearby files still use mutable bags, substring checks, and compatibility wrappers. Tool paths were relocated without finishing the migration. |
| Extensibility | Encounter subtypes and effects now have clear extension points. The weakest area is the first-room prototype: movement, search, maps, combat views, and FSM routing all name `first_room`. |
| Separation of functions | Largely successful. XML owns most widget trees. Rules own adventure, encounter, dice, equipment, and commerce behavior. Character creation, item distribution, adventure routing, and test-page session setup still mix UI, rules, and mutable state. |

Ruff currently reports 6 findings (three unused `Party` imports, an unused `game_state` assignment, an ambiguous loop name, and one test lambda). Those are small. The architectural issues below matter more.

## Intended architecture

`planning.md` asks for three distinct layers:

1.  Content definitions authored as small JSON/CSV files and loaded into typed Python objects.
2.  Runtime state for location, party condition, inventory, flags, opened content, and time.
3.  Presentation: Panda3D nodes, DirectGUI widgets, textures, and input mapping.

The intended combat shape is already drawn in the plan: encounter and session state own the fight, rules mutate combat state, the FSM modules route between screens, and `CombatPage` only renders and sends actions. Character, item, party, and map objects should stay presentation-neutral. Pages should call rules and then display results.

That design is visible in the directory layout:

```text
src/model/              domain objects, encounter definitions, map loading
src/rules/              dice, abilities, equipment, adventure, commerce, encounter loading
src/rules/encounters/   behavior for each encounter subtype
src/ui/                 widgets, XML loader, pages
src/tools/              asset generators
src/master_fsm.py       shared application state and startup
src/ui_fsm.py           menus, chargen, test pages
src/adventure_fsm.py    party, inventory, exploration, encounters
src/combat_fsm.py       combat test view
```

`src/model` and `src/rules` do not import Panda3D. That constraint is still intact and is one of the project's strongest properties.

## Where the code is in good shape

These parts should be treated as the project's rails. New work should look like them.

**Map loading and validation.** `src/model/world_map.py` is a presentation-neutral, frozen data model with thorough JSON checks: cell IDs, one-based coordinates, shared edges, start position, exterior doors, object filenames, and search discoveries. Runtime code can trust a loaded `WorldMap`.

**XML layout loading.** `src/ui/layout.py` and `docs/data_driven_ui.md` keep widget trees, typed options, named references, callbacks, radio groups, templates, and a shared action-bar theme in a restricted schema. Pages pass explicit values and handlers. The loader does not evaluate Python or bind methods by magic. That is the right authoring boundary.

**Reusable UI widgets.** `Viewport3D`, `FittedContentFrame`, `ActionBar`, and the hand-drawn check/radio buttons are real components with teardown. Combat and exploration reuse the viewport rather than inventing a second rendering widget.

**Focused rules modules.** `ability_rules.py`, `equipment_rules.py`, `commerce.py`, `party_rules.py`, and `combat_spawning.py` have a clear job. Combat spawning is especially well placed: it computes five-foot squares from the same `WorldMap` boundaries that exploration uses, and it does not pretend to be a combat engine.

**Encounter data and rules.** `data/encounters/encounters.json` and `data/maps/first_room.json` already carry IDs, choices, treasure tables, shop stock, drama-roll specs, and search discoveries. Definitions live in `model/encounter.py`, validation in `rules/encounter_data.py`, and behavior in `rules/encounters/`. Each effect has one owner, and effects are checked and rolled before the session changes. `tests/test_encounter_types.py` fails if a subtype or effect has no home.

**Dice.** `src/rules/dice.py` is the only source of in-game randomness. Gameplay rolls accept an injectable roller, and art and sound variation use a separate generator.

**Tests.** All 375 tests passed on macOS at this refresh. Rules tests generally construct a session, call a function, and assert state. Graphics tests use offscreen ShowBase and check teardown. Layout tests exercise the XML loader without playing the whole game. Coverage is stronger for maps, encounters, commerce, search, and viewport lifetime than for character-creation correctness or page-destroy consistency.

**Planning honesty.** `planning.md` already records the important unfinished work: inventory move/transfer correctness, character-sheet mutation during render, first-room special cases, time-cost policy, unused encounter effects, and the absence of disk saves. This review agrees with that list and adds the code-level reasons those items keep recurring.

## Spaghetti assessment

Spaghetti here means hidden coupling, duplicated control flow, and hubs that accumulate unrelated responsibilities. By that measure the project is in an early-warning stage.

### Healthy seams

-   Pages send named messenger events; the FSM changes state.
-   FSM handlers are grouped by concern, with shared state declared in one place.
-   Adventure movement and search live in `rules/adventure.py` and return small result objects.
-   `rules/encounter_rules.py` dispatches to the subtype modules in `rules/encounters/`, which update `GameSession`.
-   Equipment and shop transactions live in rules and raise `ValueError`/`EquipmentError` for the page to display.
-   XML layouts describe most DirectGUI trees.

### Tangled seams

**The FSM is split by file but remains one object.** `MasterFSM` inherits `UiFsm`, `AdventureFsm`, and `CombatFsm`, so every handler still shares one namespace. The mixins reach across each other: `adventure_fsm.py` uses `handle_party_done` and `main_item_management` from `ui_fsm.py` and `handle_combat_test_requested` from `combat_fsm.py`; `ui_fsm.py` uses `main_begin_adventuring` and writes `_combat_return_state`; `combat_fsm.py` calls `return_to_test_pages`. This is acceptable at the current size. Keep cross-mixin calls few and obvious as combat grows.

**Adventure routing is still decided in FSM handlers.** `adventure_state()` is now a plain function, but `main_begin_adventuring`, `handle_encounter_choice`, and `handle_treasure_done` each repeat the pending treasure/shop check or the restart of `entrance_door`. `adventure_fsm.py` also hosts the drama-roll modal and special-cases one art path. A flag-dependent ending or a combat handoff will add branches here unless routing moves into rules.

**`GameSession` is a broad record.** It holds party, location, flags, encounters, treasure, shop state, drama-roll results, and the clock. That is acceptable for one in-memory adventure. `shop_states` and `drama_roll_result` are now typed. The session has no methods of its own beyond the time display, and callers mutate it freely.

**`Character` is a mutable attribute bag that imports rules on demand.** Derived values (`armor_class`, `encumbrance`, `movement_rate`, `carrying_capacity`) live on the model and call into rules. `add_item()` still accepts both modern `Item` objects and legacy name/quantity tuples. Chargen, tests, and the FSM all write fields directly. There is no single construction path that leaves a character valid.

**Inventory has two representations and a two-way dependency with rules.** `Inventory` stores `Item` objects, equipment slots, container contents, and hand occupancy, then imports encumbrance rules to reject overweight adds. `Character.add_item()` can still append an `InventoryItem` from `encumbrance_rules`. Gold lives on the character, not in the inventory, and encumbrance adds it later. `Party.add_member()` / `remove_member()` exist, while production and tests also assign or append `party.members` directly.

**Adventure flow has two doors in and two doors out.** Normal play uses the authored `entrance_door` and `room_exit` encounters. `adventure.apply_choice()` still implements a legacy enter-room and first-exit path, which Test Pages and doorways without an encounter still reach. `planning.md` already notes that re-entry starts at the entrance destination rather than resuming the prior room position. The FSM, exploration page, and adventure rules all know about this.

**First-room identity is compiled into the rules and UI.** `adventure.FIRST_ROOM_MAP` is loaded at import. Movement, search, turning, scene text, exploration rendering, combat test view, and `adventure_state()` all check `FIRST_ROOM_ID` or use that one map. A second area cannot reuse the current functions without another round of conditionals.

**Presentation helpers live in the wrong files.** `RoomViewportMixin` and the stone shader sit in `exploration_page.py`, then `CombatPage` imports them. Signpost placement is a UI table keyed by encounter ID. `character_creation.py` builds Panda color tags. The drama-roll dialog is an entirely code-built modal while neighboring pages are XML-backed.

**Item management is three screens in one class.** `ItemManagement` handles the test shop, treasure distribution, and adventure shops. The module docstring says game decisions remain in rules; the page still clones items, checks capacity, rolls back failed pickups, and moves pooled items into the treasure list. Its trial-`Inventory` pooling path serves only tests, because the game passes a list.

**Test mode shares a file with menu navigation.** `ENABLE_TEST_PAGES` is currently `True`. Test-page entry deep-copies the live character list, party, and session, then fills missing stats, inventory, and armor. That isolation is useful. It also accounts for more than half of `ui_fsm.py` and is a second game-setup path that production chargen does not use.

These issues are still local enough to fix. They become spaghetti if the next agents keep adding branches to the same files.

## Cross-cutting findings

### 1. Keep rules and models one-way

`Character`, `Item`, and `Inventory` import rules from inside methods to avoid circular imports. `encumbrance_rules.py` imports `Inventory`. `Item.total_weight` calls `total_encumbrance`. The plan already flags this two-way dependency. The cleaner direction is:

-   Models store data and simple invariants (quantity, slot occupancy, container membership).
-   Rules compute weight, capacity, AC, movement, and whether an add/transfer is legal.
-   Pages and session commands call rules, then mutate through one inventory API.

Capacity checks belong in equipment/encumbrance rules. `Inventory.add()` currently mutates, measures, and rolls back. That is hard to keep atomic once containers, equipped items, and gold are all involved.

### 2. Move adventure routing out of the FSM handlers

The FSM split is done. The next, smaller step is to let rules decide where the adventure goes after an action, while `adventure_fsm.py` requests states and owns page lifetime. A small command layer could offer:

-   `begin_adventure(session)`
-   `handle_encounter_choice(session, choice)`
-   `finish_distribution(session)`
-   `resume_adventure(session)`

Each command would update the session and return the next screen plus the scene to show. One shared `resume_adventure(session)` would remove the repeated pending treasure/shop and entrance-door checks in `main_begin_adventuring`, `handle_encounter_choice`, and `handle_treasure_done`. Do this when the flag-dependent ending or the combat handoff needs it. Drama-roll presentation can stay in `adventure_fsm.py` behind a public page method for the modal state.

Test-page session setup and the test-character factory can move to their own module, so menu navigation stops carrying fixture construction.

### 3. Give `Character` one valid shape

A created character currently depends on the chargen page to set race, class, levels, THAC0, attack table, HP, saves, XP factors, name, and model. Incomplete characters still travel through party assignment, sheets, and test pages, which is why `ui_fsm.py` has `_complete_test_character()`.

Needed improvements, in order:

1.  A factory or chargen command that produces a complete level-1 character.
2.  Class-based THAC0 instead of the `Character` default of 19.
3.  Alignment requirements for Paladin (Lawful) and Ranger (Lawful or Neutral), which `docs/classes.txt` lists and `pcclass.meets_requirements()` currently skips.
4.  Prime-requisite XP factors that actually cover 13–15. The current tables use `1.05 if 15 <= score <= 15`, so 13 and 14 receive no bonus. `docs/classes.txt` says 13–15 is +5%.
5.  Exact prime-requisite checks. `is_prime_requisite()` uses `stat in 'dexterity'`, which is a substring test.
6.  First-page Next should refuse to continue until race, alignment, gender, class, and rolled stats exist. Planning already lists this.

`Race.Duegar` is also misspelled relative to `docs/races.txt` (`Duergar`). Tests and UI will keep the typo until it is fixed deliberately.

### 4. Collapse inventory onto `Item`

`InventoryItem` and `Character.add_item()` exist so older tests and setup code can add named goods. The live game uses `Item`. Keep one type. After that, `encumbrance_rules` can stop accepting strings, mappings, and duck-typed objects.

Also finish the inventory operations the plan already names: atomic moves, container transfers, and failed pickups. `transfer_item()` removes from the source, adds to the target, then re-adds on failure; equipment slots cleared by `remove()` are not restored. `move_to_container()` detaches the item before validation succeeds.

### 5. Make area lookup session-driven

Before a second room exists, add a single map registry:

```python
def map_for_session(session) -> WorldMap | None:
    ...
```

Movement, search, turning, exploration rendering, and combat spawning should ask for that map. `FIRST_ROOM_MAP` can remain the first entry. This is the smallest change that stops first-room conditionals from spreading into combat.

### 6. Finish tightening encounter loading

Encounter loading and execution are now separate. Three smaller gaps remain:

-   `ENCOUNTERS` and `TREASURE_TABLES` still load at import. Tests share those globals and patch them with `monkeypatch.setitem`, and the startup path is implicit. Load them explicitly when a second content file or save/load makes that worthwhile.
-   Unknown map encounter IDs do nothing, and teleport destinations are not checked against map data. The reserved-ID behavior is documented. As content grows, a startup check or a test that authored IDs and destinations exist would catch mistakes without changing the runtime rule.
-   Unsupported effects load successfully and raise `NotImplementedError` only when chosen. `adventure_fsm.py` does not handle that error. Rejecting them at load time, or in a content test, would surface the problem earlier.

Most subtype modules only forward to `shared.py`. That is cheap scaffolding; leave it until a subtype needs its own behavior.

### 7. Standardize page lifetime

Newer pages (`ExplorationPage`, `CombatPage`, `MatteMenu`, `TestPagesPage`) implement `destroy()`. Older pages often rely on `ui.clear_gui()` and FSM `ignore()` calls. Party assignment, delete, character sheet, and item management pages are not stored on the FSM, and the stored chargen page is never destroyed, so their `DirectObject` bindings and any nested tasks are easier to leak.

Give every page the same lifetime: create, display, destroy. Store the active page on the FSM. `ui.clear_gui()` can remain the last visual reset after the page has released its own widgets, tasks, and input.

`GuiRoot.clear_gui()` only removes children of `base_frame`. Viewport buffers, fit tasks, and messenger bindings are page-owned and must be destroyed explicitly. Combat and exploration do this. Other pages should follow the same pattern before more modal screens are added.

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

Pick one public import path, keep generators in the subpackages, and give every generator the same `output_dir` / `missing_only` contract.

### 10. Treat documentation drift as a code-quality issue

The drift found in the first review has been corrected:

| Document | What was reconciled |
| --- | --- |
| `readme.md` | Encounters execute; the map description, controls, and project layout match the game. |
| `docs/encounters.md` | Trap behavior, triggers, retained treasure, unsupported effects, drama rolls, and authored content. |
| `docs/map_object_placement.md` | Searchable objects and how search discoveries work. |
| `docs/encounter_signposts.md` | The signpost model exists; which encounters can have signs. |
| `docs/drama_dice_assets.md` | The dialog is implemented and uses the 2D images. |
| `docs/data_driven_ui.md` | `<defaults>`, the combat page layout, and code-built UI. |
| `planning.md` | Current test results, authored drama-roll and shop content, the Give picker, and completed roadmap work. |

`docs/classes.txt` and `docs/races.txt` are design references. Where the code disagrees with them, as with XP bonuses and alignment requirements, fix the code. The race level limits and the Knight's liege alignment are not implemented.

When a rule changes, update the matching doc in the same change.

## Module notes

### Application entry and navigation

**`src/rpg_box.py`**  
Tiny ShowBase launcher. It loads `config/conf.prc` by relative path, so the process cwd matters. `game_state` is unused. Fine as a launcher if it stays this small.

**`src/master_fsm.py`**  
Declares shared state, combines the three mixins, and picks the first screen. It re-exports `ENABLE_TEST_PAGES`, which nothing reads from here; changing that copy would have no effect, so the re-export can go.

**`src/ui_fsm.py`**  
Menus, chargen handoff, and the test-page workflow. Panda FSM naming (`enterMain`, `exitCover`) is required and well understood. The test-character factory and session isolation are the bulk of the file. `handle_main_done` listens for a `main_finished` event that no page sends.

**`src/adventure_fsm.py`**  
Adventure, party, and inventory screens. Repeated routing, direct mutation of `page._modal_active`, and the hard-coded `stone_doorway.png` check are the main concerns. Several pages are discarded after creation, so exit handlers cannot call `destroy()`.

**`src/combat_fsm.py`**  
A small, clean home for the combat screen's lifetime and return path. Keep combat rules out of it.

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
The right object, now fully typed. Time display assumes a noon start. `treasure_contents` and `pending_treasure` deliberately share one list, so a future save format must preserve that link. Add combat as one dedicated state object.

**`src/model/encounter.py`, `shop.py`, `saving_throw.py`**  
Frozen, presentation-neutral definitions. `Encounter.scene()` documents its mapping, though scenes remain plain dictionaries shared with `adventure.py` and the pages.

**`src/model/world_map.py`**  
Best model file in the project. `event_ids` are parsed and unused at runtime; leave them inert until a real event needs them. The module-level `FIRST_ROOM_MAP_PATH` is a prototype convenience that should become one entry in an area table.

### Rules

**`src/rules/ability_rules.py`**  
Clear tables and aliases. Good candidate for the style other rules should follow.

**`src/rules/character_creation.py`**  
Stat rolling and adjustment application belong here. `build_ability_score_lines()` and the related display helpers return UI-formatted strings, including Panda color codes. Keep numeric results in rules and formatting in the chargen page.

**`src/rules/combat_rules.py`**  
THAC0 and saving-throw tables are data-heavy but localized. `roll_saving_throw()` and encounter traps both use `dice.roll_save` but disagree on missing targets. Combat can reuse this file if attack resolution stays out of the page.

**`src/rules/combat_spawning.py`**  
Focused and testable. Formation search is intricate, which is acceptable for geometry. Keep it free of tokens, cameras, and encounter IDs.

**`src/rules/leveling_rules.py`**  
Saving-throw updates and HP rolling are in the right place. They mutate the character, which is consistent with the current model style. Multiclass HP averaging is documented in comments.

**`src/rules/equipment_rules.py`**  
Equip/unequip/AC are clear. Armor class is looked up by item name (`leather`, `chainmail`, `plate mail`) with a `BASE_AC` fallback. Name-based tables will break as soon as two items share a display name; item IDs or explicit AC fields would age better. `transfer_item()` needs the atomicity work already listed in the plan.

**`src/rules/encumbrance_rules.py`**  
The miscellaneous-item allowance is implemented and tested. The weight table duplicates CSV data under `data/tables/`. The plan already asks which source is authoritative. Supporting many item shapes is the main source of complexity.

**`src/rules/commerce.py`**  
Shop buy/sell/appraise and gold pooling are among the cleaner rule modules. `buy()` rolls gold back if inventory add fails. `sell()` checks remaining capacity after the hypothetical sale. Gold weighing one coin per piece is stated and used by encumbrance.

**`src/rules/party_rules.py`**  
A good example of extracting page state into rules. Party assignment is easier to test because of this class.

**`src/rules/adventure.py`**  
The exploration command module. Result objects are clear. Every function still assumes the first room, and `apply_choice()` is a legacy door beside the encounter teleports. Search spends time even when nothing is found, which is documented. Map lookup, time policy, and shared routing are the next extensions this file needs.

**`src/rules/encounter_data.py`**  
Strict validation with clear errors. It is the largest rules file, which is reasonable for a schema loader.

**`src/rules/encounter_rules.py` and `src/rules/encounters/`**  
A thin dispatcher over per-subtype modules. `shared.py` reaches the effect owners through a deferred import to avoid a cycle. `trap.enter` repeats the saving-throw call that `shared.enter` makes. Entry damage is written to HP immediately and reported as a string on the session. Drama-roll success/failure currently produces a report and no authored consequence, as the plan says.

**`src/rules/dice.py`**  
Complete and well tested. New mechanics belong here.

### UI infrastructure

**`src/ui/gui.py`**  
The shared theme, action bar, fitted content frame, and sound reload belong together. `FittedContentFrame` runs a per-frame task, which is justified for responsive text. `Gui = GuiRoot` is an alias. Sound generation at UI construction couples presentation startup to asset tools; that is acceptable if generators stay idempotent. `make_button()` and `make_button_row()` repeat styling that now lives in `action_bar_theme.xml`.

**`src/ui/layout.py`**  
Well-scoped. Error messages are specific. Templates, radio groups, `<defaults>`, and `<add>` cover current pages. Keep resisting expressions and loops in XML.

**`src/ui/viewport.py`**  
Owns buffer, camera, texture card, resize, and destroy. Exploration and combat still read private fields (`_buffer`, `_camera`, `_art_card`) through `RoomViewportMixin`. Public accessors would keep the widget boundary intact.

**`src/ui/drama_roll_dialog.py`**  
Self-contained modal. It generates missing dice assets on open, shows atlas faces, and retains a result until Continue. It is code-built rather than XML-backed, which is reasonable for a modal, but its `FACE_LABELS` copy the generator's face order, and it is the only screen that knows dice-face UV layout. Extract face/UV helpers if a second consumer shows up.

### Pages

**`cover_page.py`, `main_menu_page.py`, `party_assign_page.py`, `delete_character_page.py`**  
Small XML pages. Main menu still prints button traces and has stub Modify/Load/Save handlers. Cover and main-menu quit call `sys.exit(0)` from the page and bypass the FSM. Party assignment correctly uses `PartyRules`. Delete keeps selection in the page, which is fine for a one-shot screen.

**`chargen_page.py`**  
The oldest large page. It uses XML for the frame and templates for pickers, then keeps chargen rules in button handlers: requirement checks, XP colors, adjustment math, THAC0 display, HP rolling, and name submit. Debug prints remain. First-page Next is always available. Page 2 is a second `Chargen` instance that receives the character object; the FSM also has a test-page shortcut around that handoff. This page should become a view over a chargen session object.

**`character_sheet_page.py`**  
XML layout, fitted text, and wound colors are in good shape. `refresh_sheet()` still calls `leveling_rules.update_saving_throws()`, so rendering mutates the character. Compute or refresh saves when class/level changes, and let the sheet display stored values. `_armor_class()` is unused leftover; the sheet already reads `character.armor_class`.

**`item_management_page.py`**  
Functionally important and structurally overloaded. Hard-coded `SHOP_ITEMS` implement the main-menu test shop. Treasure and shop modes reuse the same class through constructor flags. Give has a target picker, but transfer/capacity failures still need the rules review named in the plan. Pooling during treasure distribution is page logic.

**`matte_menu_page.py`**  
The shared adventure chrome: party list, status, story, art, choices. It is large because it owns party selection, nested character-sheet display, and template refresh. Nested sheet teardown destroys frames by attribute rather than a sheet `destroy()` method. `_modal_active` is a private flag poked by `adventure_fsm.py`.

**`exploration_page.py`**  
Inherits `MatteMenu` and mixes in room rendering. Inheritance reuses party/status/story, and it also couples exploration to matte internals. The mixin builds the whole first-room scene, including shader, lighting, objects, and signposts. Movement correctly calls adventure rules and plays footsteps. Authored door encounters take priority, and a local exit prompt remains for doorways without one. Rebuilding the action bar for search leaves old template names in the loader. Keep one exit path.

**`combat_page.py`**  
A presentation prototype, as the plan says. Camera framing, cutaways, layout math, and token placement make it the largest page. It reuses `FIRST_ROOM_MAP` and places sample tokens with `combat_spawning`. Combat rules must not grow inside this file. When combat becomes real, spawn positions and later movement should come from session-owned combat state.

**`slideshow.py`, `narrative_page.py`**  
Old task-loop pages. Narrative still contains commented debug loads and print traces. They are isolated from the adventure loop. Leave them unless intro/demo becomes a priority.

**`test_pages_page.py`**  
Useful developer surface. Asset regeneration belongs here. It currently knows output directories and filename patterns for sounds, textures, and UI art; those details should stay in the generators.

### Tools

**`src/tools/tex/*`, `drawings/*`, `sounds/*`**  
The actual generators are straightforward Pillow/NumPy scripts. Texture generation depends on Panda `Filename` for normal maps. Sound generation is deterministic, which tests can rely on.

**Compatibility wrappers**  
Useful during a move, costly if they stay forever. See the tools-layout finding above.

**`src/tools/generate_drama_dice.py`**  
A complete asset pipeline: icons, face atlases, roll-face sheets, coin reliefs, and `.egg` models. It is long because the geometry is real, and it is internally organized. Keep it as a tool. Do not let page code grow a second dice renderer; the dialog already consumes these outputs.

**`src/tools/generate_drawings.py`**  
Still at the tools root and still the implementation, unlike the relocated generators.

### Tests

The suite is a project asset. Twenty-nine modules cover rules, data validation, layouts, viewports, generated assets, and page flows. Patterns to keep:

-   Deterministic dice via injected rollers or a replaced `dice.default_roll_die`
-   Structural tests that keep randomness in `dice.py` and give every encounter subtype and effect an owner
-   Offscreen ShowBase with explicit `destroy()`
-   Rules tests that do not open a window

Patterns to tighten:

-   Tests use the FSM's private `_make_test_character` helper as a character factory. A shared test factory would stop tests from depending on navigation internals.
-   `tests/test_item_management_page.py` uses a fake layout loader and widget stubs. That keeps the test fast, and it also means the real XML page can drift from the fake.
-   Several graphics tests inspect private page fields and node names such as `boundary-*`. That is acceptable for a renderer, and it makes scene-graph renames expensive.
-   There is no `tests/conftest.py`; each graphics test repeats ShowBase setup.
-   Pre-commit is configured with an empty `repos` list, and Ruff is a dependency without a `[tool.ruff]` policy. Lint is available and unused as a gate.

Character-creation rules, prime-requisite tables, and first-page completion are thinly tested compared with encounters and inventory. Those gaps match the bugs listed above.

## Consistency issues worth fixing while nearby

These are smaller than the structural items, and they are cheap if done during related work:

-   Replace debug `print()` calls in chargen, main menu, narrative, and `ui_fsm.py`.
-   Use `Party.add_member()` / `remove_member()` everywhere, or delete the methods and document list ownership.
-   Stop pages from reading `viewport._buffer` and similar private attributes.
-   Consider a typed scene object shared by `Encounter.scene()`, `adventure.scene_for_session()`, and the pages.
-   Give chargen, sheet, and item pages the same `destroy()` contract as exploration and combat.
-   Align path helpers. Pages compute project root with `parents[3]`; `gui.asset_path()` already exists.
-   Keep `ENABLE_TEST_PAGES` off for ordinary play once the intro path is the default again. The flag is currently on.

## Recommended order of work

This follows `planning.md`: validate the current loop, then harden demonstrated failures, then add the next slice. The review adds only the structural work needed to keep later slices from thickening the hubs.

Done since the first review: docs reconciled with current behavior, the FSM split by concern, encounter loading split from runtime, and dice unified.

1.  **Play and test the current room**, as the plan asks. Record inventory, shop, trap, treasure, door, and resume failures before refactoring UI.
2.  **Fix demonstrated correctness bugs** that the plan and this review both name: inventory moves/transfers, chargen completion and class tables, character-sheet mutation, and any playtest blockers.
3.  **Share adventure routing in rules** when the flag-dependent ending needs it, and keep `adventure_fsm.py` as the page switcher.
4.  **Introduce session map lookup** and one inventory type before a second room or combat state is added.
5.  **Add combat state to the session**, start it from `rules/encounters/combat.py`, then let `CombatPage` render it. Do not grow rules inside the combat page.
6.  **Load encounter data explicitly** and check cross-references when content grows or saves need it.
7.  **Add save/load** only after session fields and inventory identity are stable enough to serialize.

Avoid, unless a concrete failure demands them:

-   A second layout framework or visual editor
-   Generic repositories before persistence or a second area needs them
-   A page-inheritance cleanup of matte/exploration for its own sake
-   Rewriting the drama-dice generator or stone shader for style

## File-level summary

| File | Lines | Role | Review note |
| --- | --- | --- | --- |
| `src/tools/generate_drama_dice.py` | 842 | Dice asset pipeline | Keep as a tool; already cohesive. |
| `src/ui/pages/exploration_page.py` | 543 | Room view + scene mixin | Move mixin/shader to a scene module; drop first-room hardcoding. |
| `src/ui/pages/combat_page.py` | 536 | Combat test presentation | Keep presentation-only until combat state exists. |
| `src/ui/pages/chargen_page.py` | 493 | Character creation UI and flow | Move remaining chargen rules out; validate Next. |
| `src/ui/pages/matte_menu_page.py` | 435 | Adventure chrome | Shared and useful; formalize sheet overlay teardown. |
| `src/ui/gui.py` | 417 | Theme and shared widgets | Keep; drop styling duplicated from the XML theme. |
| `src/ui_fsm.py` | 409 | Menus, chargen flow, test sessions | Move test fixtures to their own module. |
| `src/rules/encounter_data.py` | 383 | Load and validate encounters | Keep; load explicitly later. |
| `src/ui/pages/item_management_page.py` | 369 | Items, treasure, shops | Split modes or push remaining transactions into rules. |
| `src/ui/layout.py` | 369 | XML DirectGUI loader | Keep as the UI authoring boundary. |
| `src/adventure_fsm.py` | 304 | Adventure and party screens | Share repeated routing in rules. |
| `src/model/world_map.py` | 294 | Map model and loader | Keep; generalize path lookup later. |
| `src/model/pcclass.py` | 253 | Class tables and requirements | Data-heavy; fix XP/alignment/prime-req checks. |
| `src/rules/combat_spawning.py` | 248 | Tactical placement | Keep independent of combat rules. |
| `src/ui/pages/character_sheet_page.py` | 225 | Character sheet | Stop mutating saves while rendering. |
| `src/rules/adventure.py` | 209 | Exploration commands | Session map lookup and one door path. |
| `src/rules/dice.py` | 208 | Dice and randomness | Keep as the only random source. |
| `src/model/encounter.py` | 201 | Encounter definitions | Keep presentation-neutral. |
| `src/ui/drama_roll_dialog.py` | 198 | Drama-roll modal | Fine as a modal; keep roll rules outside. |
| `src/ui/viewport.py` | 191 | 3D UI viewport | Keep; expose camera/buffer cleanly. |
| `src/rules/encumbrance_rules.py` | 188 | Weight and movement | Collapse item shapes; pick table authority. |
| `src/rules/ability_rules.py` | 167 | Ability modifiers | Keep as the rules style guide. |
| `src/rules/combat_rules.py` | 155 | THAC0 and saves | Reuse for combat; align missing-save policy. |
| `src/rules/commerce.py` | 134 | Gold and shops | Keep; good transaction style. |
| `src/rules/encounter_rules.py` | 48 | Encounter dispatch | Keep thin. |
| `src/master_fsm.py` | 45 | Shared state and startup | Keep small. |
| `src/combat_fsm.py` | 43 | Combat screen lifetime | Keep rules out. |
| `src/rules/encounters/` (9 files) | 451 | Subtype behavior and effects | Keep; fill in subtypes as content needs them. |
| Remaining pages, model, rules, tools, tests | — | Supporting code | Mostly sized well; finish migrations and lifetime contracts. |

## Closing judgment

The project has a workable architecture, and the recent refactors show it can be kept that way. The XML loader, map validator, commerce rules, dice module, encounter modules, combat placement, and Panda-free rules layer give new features clear places to go. Chargen, inventory dual-representation, first-room hardcoding, and the routing left in `adventure_fsm.py` are the places where new work currently takes the shortest path and leaves a longer path for the next change.

Keep new features on the existing rails: data in JSON, state on the session, decisions in rules, widgets in XML/pages, and navigation in the FSM modules. When a change needs a new branch in `adventure_fsm.py` or another `if area_id == FIRST_ROOM_ID`, that is the signal to extend the shared command or lookup instead of adding another special case.
