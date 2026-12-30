# Summary

The spaghetti risk is concentrated in a few hubs that every new feature currently passes through:

- **`MasterFSM`** (768 lines) mixes navigation, adventure routing, drama-roll presentation, asset setup, and test-session fixtures.
- **`encounters.py`** (800 lines) is loader, schema, and runtime engine in one file.
- **`Character` / `Inventory`** keep two item types, model→rules imports, and direct list mutation of `party.members`.
- **First-room identity** is compiled into movement, search, rendering, combat, and FSM routing.

A few correctness issues showed up while reading the rules against `docs/`:

- Prime-requisite XP uses `15 <= score <= 15`, so 13–14 get no +5% bonus.
- Paladin/Ranger alignment requirements from `docs/classes.txt` are not enforced.
- `docs/encounters.md` describes a different `rocks_fall` trap than the code and tests.
- Chargen Next is available before the first page is complete, and the character sheet still recalculates saves while rendering.

# RPG Box code review

Review date: 2026-12-30

This review covers the Python in `src/`, `tests/`, and the project root. It judges the code against the goals in `planning.md` and the design notes in `docs/`: one polished short adventure, prove the play loop first, keep content definitions, runtime state, and presentation distinct, and keep rules/model free of Panda3D.

The project is **not** an unmanageable tangle. It has a recognizable layered layout, a growing rules package that can run without the window, data files for the first room and encounters, an XML layout loader that keeps widget trees out of most page classes, and a substantial automated test suite. The spaghetti risk is concentrated in a few places that every new feature currently has to pass through: `MasterFSM`, `GameSession`, `Character`/`Inventory`, and the encounter/adventure routers. Those hubs are still readable today. They will become hard to change if combat, a second area, and persistence are added on top of the current shortcuts.

The useful next work is to keep the existing seams honest and to shrink those hubs before adding breadth. A general UI rewrite, a content-repository framework, or a page-by-page cleanup campaign would spend effort where the architecture is already good enough.

## Verdict by review goal

| Goal | Assessment |
| --- | --- |
| Elegance | Mixed. Newer modules (`world_map.py`, `layout.py`, `viewport.py`, `combat_spawning.py`, `commerce.py`) are careful and small. Older character-creation code, `encounters.py`, and `MasterFSM` carry leftover naming, print statements, and special cases. |
| Modularity | The package split is right. Cross-layer shortcuts still leak: models call rules, rules format Panda color tags, UI pages reach into private viewport fields, and encounter loading happens at import time. |
| Consistency | Uneven. Some files use dataclasses, type hints, and explicit error types. Nearby files still use mutable bags, substring checks, and compatibility wrappers. Tool paths were relocated without finishing the migration. |
| Extensibility | Weakest around the first-room prototype. Movement, search, maps, combat views, and FSM routing all name `first_room`. Adding a second area, real combat, or saves currently means editing the hubs rather than plugging into them. |
| Separation of functions | Started and partly successful. XML owns most widget trees. Rules own a lot of adventure, encounter, equipment, and commerce behavior. Character creation, item distribution, encounter routing, and test-page session setup still mix UI, rules, and mutable state. |

Ruff currently reports 7 findings (unused `Party` imports, an unused `game_state` assignment, an ambiguous loop name, and one test lambda). Those are small. The architectural issues below matter more.

## Intended architecture

`planning.md` asks for three distinct layers:

1. Content definitions authored as small JSON/CSV files and loaded into typed Python objects.
2. Runtime state for location, party condition, inventory, flags, opened content, and time.
3. Presentation: Panda3D nodes, DirectGUI widgets, textures, and input mapping.

The intended combat shape is already drawn in the plan: encounter and session state own the fight, rules mutate combat state, and `CombatPage` only renders and sends actions. Character, item, party, and map objects should stay presentation-neutral. Pages should call rules and then display results.

That design is visible in the directory layout:

```text
src/model/     domain objects and map loading
src/rules/     dice, abilities, equipment, adventure, encounters, commerce
src/ui/        widgets, XML loader, pages
src/tools/     asset generators
src/master_fsm.py  navigation and page lifetime
```

`src/model` and `src/rules` do not import Panda3D. That constraint is still intact and is one of the project's strongest properties.

## Where the code is in good shape

These parts should be treated as the project's rails. New work should look like them.

**Map loading and validation.** `src/model/world_map.py` is a presentation-neutral, frozen data model with thorough JSON checks: cell IDs, one-based coordinates, shared edges, start position, exterior doors, object filenames, and search discoveries. Runtime code can trust a loaded `WorldMap`.

**XML layout loading.** `src/ui/layout.py` and `docs/data_driven_ui.md` keep widget trees, typed options, named references, callbacks, radio groups, and templates in a restricted schema. Pages pass explicit values and handlers. The loader does not evaluate Python or bind methods by magic. That is the right authoring boundary.

**Reusable UI widgets.** `Viewport3D`, `FittedContentFrame`, `ActionBar`, and the hand-drawn check/radio buttons are real components with teardown. Combat and exploration reuse the viewport rather than inventing a second rendering widget.

**Focused rules modules.** `ability_rules.py`, `equipment_rules.py`, `commerce.py`, `party_rules.py`, and `combat_spawning.py` have a clear job. Combat spawning is especially well placed: it computes five-foot squares from the same `WorldMap` boundaries that exploration uses, and it does not pretend to be a combat engine.

**Encounter data.** `data/encounters/encounters.json` and `data/maps/first_room.json` already carry IDs, choices, treasure tables, shop stock, drama-roll specs, and search discoveries. The game is moving toward authored content rather than hard-coded scene text.

**Tests.** Rules tests generally construct a session, call a function, and assert state. Graphics tests use offscreen ShowBase and check teardown. Layout tests exercise the XML loader without playing the whole game. Coverage is stronger for maps, encounters, commerce, search, and viewport lifetime than for character-creation correctness or page-destroy consistency.

**Planning honesty.** `planning.md` already records the important unfinished work: inventory move/transfer correctness, character-sheet mutation during render, first-room special cases, time-cost policy, unused encounter effects, and the absence of disk saves. This review agrees with that list and adds the code-level reasons those items keep recurring.

## Spaghetti assessment

Spaghetti here means hidden coupling, duplicated control flow, and hubs that accumulate unrelated responsibilities. By that measure the project is in an early-warning stage.

### Healthy seams

- Pages send named messenger events; the FSM changes state.
- Adventure movement and search live in `rules/adventure.py` and return small result objects.
- Encounter resolution lives in `rules/encounters.py` and updates `GameSession`.
- Equipment and shop transactions live in rules and raise `ValueError`/`EquipmentError` for the page to display.
- XML layouts describe most DirectGUI trees.

### Tangled seams

**`MasterFSM` is the application, not just a navigator.** At 768 lines it creates pages, generates assets, builds test characters, isolates test sessions, starts the entrance encounter, routes drama rolls, sends treasure to item management, and decides whether the next screen is exploration or a matte menu. Several adventure branches are copied in more than one handler: pending treasure/shop, return to the dungeon entrance, and `_adventure_state()`. A combat lifecycle, a second map, or save/load will land in this file unless routing is extracted first.

**`GameSession` is a grab bag.** It holds party, location, flags, encounters, treasure, shop state, drama-roll results, and the clock. That is acceptable for one in-memory adventure. Fields such as `shop_states: dict` and `drama_roll_result: object` are untyped, and the session has no methods of its own beyond the time display. Callers mutate it freely.

**`Character` is a mutable attribute bag that imports rules on demand.** Derived values (`armor_class`, `encumbrance`, `movement_rate`, `carrying_capacity`) live on the model and call into rules. `add_item()` still accepts both modern `Item` objects and legacy name/quantity tuples. Chargen, tests, and the FSM all write fields directly. There is no single construction path that leaves a character valid.

**Inventory has two representations and a two-way dependency with rules.** `Inventory` stores `Item` objects, equipment slots, container contents, and hand occupancy, then imports encumbrance rules to reject overweight adds. `Character.add_item()` can still append an `InventoryItem` from `encumbrance_rules`. Gold lives on the character, not in the inventory, and encumbrance adds it later. `Party.add_member()` / `remove_member()` exist, while production and tests also assign or append `party.members` directly.

**Adventure flow has two doors in and two doors out.** `adventure.apply_choice()` still implements a legacy enter-room and first-exit path. Authored `entrance_door` and `room_exit` encounters teleport independently. `planning.md` already notes that re-entry starts at the entrance destination rather than resuming the prior room position. The FSM, exploration page, and adventure rules all know about this.

**Encounter resolution is a special-case switch.** `resolve_encounter()` applies teleport, flags, treasure, and shop, then raises `NotImplementedError` for damage, item reward, recruitment, and combat. Saving-throw damage is a separate entry hook. Drama rolls are another entry path owned by the FSM and a modal dialog. Subtypes in JSON are mostly labels.

**First-room identity is compiled into the rules and UI.** `adventure.FIRST_ROOM_MAP` is loaded at import. Movement, search, turning, scene text, exploration rendering, combat test view, and FSM state choice all check `FIRST_ROOM_ID` or use that one map. A second area cannot reuse the current functions without another round of conditionals.

**Presentation helpers live in the wrong files.** `RoomViewportMixin` and the stone shader sit in `exploration_page.py`, then `CombatPage` imports them. Signpost placement is a UI table keyed by encounter ID. `character_creation.py` builds Panda color tags. The drama-roll dialog is an entirely code-built modal while neighboring pages are XML-backed.

**Item management is three screens in one class.** `ItemManagement` handles the test shop, treasure distribution, and adventure shops. Pooling logic for the treasure path constructs a trial `Inventory` inside the page. The module docstring says game decisions remain in rules; the page still clones items, checks capacity, and rolls back failed pickups.

**Test mode is woven through the live FSM.** `ENABLE_TEST_PAGES` is currently `True`. Test-page entry deep-copies the live character list, party, and session, then fills missing stats, inventory, and armor. That isolation is useful. It also means `MasterFSM` owns a second game-setup path that production chargen does not use.

These issues are still local enough to fix. They become spaghetti if the next agents keep adding branches to the same files.

## Cross-cutting findings

### 1. Keep rules and models one-way

`Character`, `Item`, and `Inventory` import rules from inside methods to avoid circular imports. `encumbrance_rules.py` imports `Inventory`. `Item.total_weight` calls `total_encumbrance`. The plan already flags this two-way dependency. The cleaner direction is:

- Models store data and simple invariants (quantity, slot occupancy, container membership).
- Rules compute weight, capacity, AC, movement, and whether an add/transfer is legal.
- Pages and session commands call rules, then mutate through one inventory API.

Capacity checks belong in equipment/encumbrance rules. `Inventory.add()` currently mutates, measures, and rolls back. That is hard to keep atomic once containers, equipped items, and gold are all involved.

### 2. Extract application commands from the FSM

The FSM should request a state and own page lifetime. Adventure decisions can live in a small command layer, for example:

- `begin_adventure(session)`
- `handle_scene_choice(session, choice)`
- `handle_encounter_choice(session, choice)`
- `finish_distribution(session)`
- `resume_adventure(session)`

Each command would update the session and return the next screen name plus the scene to show. `_adventure_state()`, entrance-door re-entry, and pending treasure/shop routing are duplicated today in `main_begin_adventuring`, `handle_encounter_choice`, and `handle_treasure_done`. Drama-roll presentation can stay in the FSM or a dedicated modal host, while roll/complete rules stay in `encounters.py`.

Test-page session setup should move next to that host, or into `test_pages_page.py` plus a character factory, so production navigation stops carrying fixture construction.

### 3. Give `Character` one valid shape

A created character currently depends on the chargen page to set race, class, levels, THAC0, attack table, HP, saves, XP factors, name, and model. Incomplete characters still travel through party assignment, sheets, and test pages, which is why the FSM has `_complete_test_character()`.

Needed improvements, in order:

1. A factory or chargen command that produces a complete level-1 character.
2. Class-based THAC0 instead of the `Character` default of 19.
3. Alignment requirements for Paladin (Lawful) and Ranger (Lawful or Neutral), which `docs/classes.txt` lists and `pcclass.meets_requirements()` currently skips.
4. Prime-requisite XP factors that actually cover 13–15. The current tables use `1.05 if 15 <= score <= 15`, so 13 and 14 receive no bonus. `docs/classes.txt` says 13–15 is +5%.
5. Exact prime-requisite checks. `is_prime_requisite()` uses `stat in 'dexterity'`, which is a substring test.
6. First-page Next should refuse to continue until race, alignment, gender, class, and rolled stats exist. Planning already lists this.

`Race.Duegar` is also misspelled relative to `docs/races.txt` (`Duergar`). Tests and UI will keep the typo until it is fixed deliberately.

### 4. Collapse inventory onto `Item`

`InventoryItem` and `Character.add_item()` exist so older tests and setup code can add named goods. The live game uses `Item`. Keep one type. After that, `encumbrance_rules` can stop accepting strings, mappings, and duck-typed objects.

Also finish the inventory operations the plan already names: atomic moves, container transfers, give-to-selected-character, and failed pickups. `transfer_item()` removes from the source, adds to the target, then re-adds on failure; equipment slots cleared by `remove()` are not restored. `move_to_container()` detaches the item before validation succeeds.

### 5. Make area lookup session-driven

Before a second room exists, add a single map registry:

```python
def map_for_session(session) -> WorldMap | None:
    ...
```

Movement, search, turning, exploration rendering, and combat spawning should ask for that map. `FIRST_ROOM_MAP` can remain the first entry. This is the smallest change that stops first-room conditionals from spreading into combat.

### 6. Split encounter loading from encounter execution

`src/rules/encounters.py` is 800 lines because it contains dataclasses, JSON validation, treasure rolling, drama rolls, saving-throw damage, shop-state creation, and effect application. The validation style is thorough, but the file is now the content schema, the loader, and the runtime engine.

A practical split, without a general quest framework:

- `rules/encounter_data.py` — load and validate JSON
- `rules/encounters.py` — enter, resolve, drama rolls, treasure
- later `rules/combat.py` — combat lifecycle, as the plan already describes

Load encounters explicitly at startup rather than at import. Import-time loading makes tests share global `ENCOUNTERS` / `TREASURE_TABLES` and hides the startup path.

Unknown map encounter IDs currently do nothing. That reserved-ID behavior is documented. As content grows, a startup check that map IDs exist in the encounter table would catch authoring mistakes without changing the unknown-ID runtime rule if that rule is still wanted.

### 7. Standardize page lifetime

Newer pages (`ExplorationPage`, `CombatPage`, `MatteMenu`, `TestPagesPage`) implement `destroy()`. Older pages often rely on `ui.clear_gui()` and FSM `ignore()` calls. Chargen, party assignment, delete, character sheet, and item management are not stored on the FSM, so their `DirectObject` bindings and any nested tasks are easier to leak.

Give every page the same lifetime: create, display, destroy. Store the active page on the FSM. `ui.clear_gui()` can remain the last visual reset after the page has released its own widgets, tasks, and input.

`GuiRoot.clear_gui()` only removes children of `base_frame`. Viewport buffers, fit tasks, and messenger bindings are page-owned and must be destroyed explicitly. Combat and exploration do this. Other pages should follow the same pattern before more modal screens are added.

### 8. Unify dice and time

`rules/dice.py` is a seven-line helper used by chargen, HP, and saving throws. Encounter and adventure code call `random`/`randint` directly and reimplement range checks. One dice API with an injectable roller would make tests and future combat simpler.

Time is advanced in two places: movement uses party speed, search adds 600 seconds. Turning and encounter choices cost nothing. `planning.md` already asks for named time units and one advancement policy before more timed actions appear. Do that before combat rounds start touching `elapsed_seconds`.

### 9. Finish the tools layout

`planning.md` says generators now live under `src/tools/tex`, `src/tools/drawings`, and `src/tools/sounds`. The relocated files exist, and thin compatibility wrappers remain at the old import paths. The migration is incomplete:

- `src/tools/generate_drawings.py` was never moved.
- `src/tools/generate_drama_dice.py` still sits at the tools root and is the largest Python file in the project (842 lines).
- Wrappers re-export with `import *`.
- Default output directories disagree: wrappers use `parents[2]`, relocated modules use `parents[3]`. The wrappers override the default when called through the old API, so the bug is latent.
- `tools.generate_sounds.generate_sounds()` drops the `missing_only` argument that `tools.sounds.generate_sounds()` supports. Test Pages regenerates sounds through the wrapper; `GuiRoot` imports the relocated module.

Pick one public import path, keep generators in the subpackages, and give every generator the same `output_dir` / `missing_only` contract.

### 10. Treat documentation drift as a code-quality issue

Several docs no longer match the code. Agents and humans will implement the wrong behavior if they trust the stale text.

| Document | Stale or conflicting claim |
| --- | --- |
| `readme.md` | Encounter IDs are placeholders and are not executed yet. They are executed. The first-room description also understates the current map. |
| `docs/encounters.md` | `rocks_fall` is described as a 50% target chance, AC attack, and breath save for half of 1d6. The authored encounter and tests use a paralysis/petrify save and 1d4 on failure. |
| `docs/map_object_placement.md` | Objects are visual only and do not trigger encounters. Chest search is implemented. |
| `planning.md` | Generally current, but it is carrying design notes that should stay in `docs/` once the code catches up. |

When a rule changes, update the matching doc in the same change. The review found more drift in `docs/` than in `planning.md`.

## Module notes

### Application entry and navigation

**`src/rpg_box.py`**  
Tiny ShowBase launcher. It loads `config/conf.prc` by relative path, so the process cwd matters. `game_state` is unused. Fine as a launcher if it stays this small.

**`src/master_fsm.py`**  
The highest-priority structural file. Panda FSM naming (`enterMain`, `exitCover`) is required and well understood. The surrounding Python is doing too many jobs. Copied routing, test-character construction, drama-roll modal ownership, and direct mutation of `page._modal_active` are the main risks. Page objects for several states are discarded after creation, so exit handlers cannot call `destroy()`.

**`update_date.py`**  
 [x] A leftover stub. The cover already reads the commit date from Git. This file can be removed when convenient.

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
The right object, too loosely typed. Time display assumes a noon start. Shop and drama fields should get real types before combat state is added beside them.

**`src/model/world_map.py`**  
Best model file in the project. `event_ids` are parsed and unused at runtime; leave them inert until a real event needs them. The module-level `FIRST_ROOM_MAP_PATH` is a prototype convenience that should become one entry in an area table.

### Rules

**`src/rules/ability_rules.py`**  
Clear tables and aliases. Good candidate for the style other rules should follow.

**`src/rules/character_creation.py`**  
Stat rolling and adjustment application belong here. `build_ability_score_lines()` and the related display helpers return UI-formatted strings, including Panda color codes. Keep numeric results in rules and formatting in the chargen page.

**`src/rules/combat_rules.py`**  
THAC0 and saving-throw tables are data-heavy but localized. `roll_saving_throw()` uses `dice.roll`, while encounter traps roll their own d20. Combat can reuse this file if attack resolution stays out of the page.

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
The exploration command module. Result objects are clear. Every function still assumes the first room, and `apply_choice()` is a legacy door beside the encounter teleports. Search spends time even when nothing is found, which is documented. Map lookup and time policy are the next extensions this file needs.

**`src/rules/encounters.py`**  
The second structural hotspot after the FSM. Validation is strict, which is good. Runtime behavior is a growing pile of encounter kinds. Unsupported effects are parsed and then rejected at resolve time. Entry-triggered trap damage mutates HP immediately and writes a report string onto the session. Drama-roll success/failure currently produces a report and no authored consequence, as the plan says.

**`src/rules/dice.py`**  
Too small to matter yet, and bypassed by newer encounter code. Promote it or delete it; leaving two dice styles is how combat will fork.

### UI infrastructure

**`src/ui/gui.py`**  
The shared theme, action bar, fitted content frame, and sound reload belong together. `FittedContentFrame` runs a per-frame task, which is justified for responsive text. `Gui = GuiRoot` is an alias. Sound generation at UI construction couples presentation startup to asset tools; that is acceptable if generators stay idempotent.

**`src/ui/layout.py`**  
Well-scoped. Error messages are specific. Templates, radio groups, and `<add>` cover current pages. Keep resisting expressions and loops in XML.

**`src/ui/viewport.py`**  
Owns buffer, camera, texture card, resize, and destroy. Exploration and combat still read private fields (`_buffer`, `_camera`, `_art_card`) through `RoomViewportMixin`. Public accessors would keep the widget boundary intact.

**`src/ui/drama_roll_dialog.py`**  
Self-contained modal. It generates missing dice art on open, shows atlas faces, and retains a result until Continue. It is code-built rather than XML-backed, which is reasonable for a modal, but it should not be the only screen that knows dice-face UV layout if a later combat roll UI appears. Extract face/UV helpers if a second consumer shows up.

### Pages

**`cover_page.py`, `main_menu_page.py`, `party_assign_page.py`, `delete_character_page.py`**  
Small XML pages. Main menu still prints button traces and has stub Modify/Load/Save handlers. Cover quit calls `sys.exit(0)` from the page; other quits also bypass the FSM. Party assignment correctly uses `PartyRules`. Delete keeps selection in the page, which is fine for a one-shot screen.

**`chargen_page.py`**  
The oldest large page. It uses XML for the frame and templates for pickers, then keeps chargen rules in button handlers: requirement checks, XP colors, adjustment math, THAC0 display, HP rolling, and name submit. Debug prints remain. First-page Next is always available. Page 2 is a second `Chargen` instance that receives the character object; the FSM also has a test-page shortcut around that handoff. This page should become a view over a chargen session object.

**`character_sheet_page.py`**  
XML layout, fitted text, and wound colors are in good shape. `refresh_sheet()` still calls `leveling_rules.update_saving_throws()`, so rendering mutates the character. Compute or refresh saves when class/level changes, and let the sheet display stored values. `_armor_class()` is unused leftover; the sheet already reads `character.armor_class`.

**`item_management_page.py`**  
Functionally important and structurally overloaded. Hard-coded `SHOP_ITEMS` implement the main-menu test shop. Treasure and shop modes reuse the same class through constructor flags. Give currently has a target picker, which is better than always choosing the first other character, but transfer/capacity failures still need the rules review named in the plan. Pooling during treasure distribution is page logic.

**`matte_menu_page.py`**  
The shared adventure chrome: party list, status, story, art, choices. It is large because it owns party selection, nested character-sheet display, and template refresh. Nested sheet teardown destroys frames by attribute rather than a sheet `destroy()` method. `_modal_active` is a private flag poked by the FSM.

**`exploration_page.py`**  
Inherits `MatteMenu` and mixes in room rendering. Inheritance reuses party/status/story, and it also couples exploration to matte internals. The mixin builds the whole first-room scene, including shader, lighting, objects, and signposts. Movement correctly calls adventure rules and plays footsteps. Exit currently uses a local prompt when the movement result reports an exterior doorway; authored door encounters can also fire. Keep one exit path.

**`combat_page.py`**  
A presentation prototype, as the plan says. Camera framing, cutaways, layout math, and token placement make it the largest page. It reuses `FIRST_ROOM_MAP` and sample tokens. Combat rules must not grow inside this file. When combat becomes real, spawn positions and later movement should come from session-owned combat state.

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

The suite is a project asset. About thirty modules cover rules, data validation, layouts, viewports, generated assets, and page flows. Patterns to keep:

- Deterministic dice via injected rollers or monkeypatched `randint`
- Offscreen ShowBase with explicit `destroy()`
- Rules tests that do not open a window

Patterns to tighten:

- Tests import FSM private helpers (`MasterFSM._make_test_character`) as a character factory. A shared test factory would stop tests from depending on navigation internals.
- `tests/test_item_management_page.py` uses a fake layout loader and widget stubs. That keeps the test fast, and it also means the real XML page can drift from the fake.
- Several graphics tests inspect private page fields and node names such as `boundary-*`. That is acceptable for a renderer, and it makes scene-graph renames expensive.
- There is no `tests/conftest.py`; each graphics test repeats ShowBase setup.
- Pre-commit is configured with an empty `repos` list, and Ruff is a dependency without a `[tool.ruff]` policy. Lint is available and unused as a gate.

Character-creation rules, prime-requisite tables, and first-page completion are thinly tested compared with encounters and inventory. Those gaps match the bugs listed above.

## Consistency issues worth fixing while nearby

These are smaller than the structural items, and they are cheap if done during related work:

- Replace debug `print()` calls in chargen, main menu, narrative, and the FSM.
- Use `Party.add_member()` / `remove_member()` everywhere, or delete the methods and document list ownership.
- Type `GameSession` collections (`shop_states`, `drama_roll_result`).
- Stop pages from reading `viewport._buffer` and similar private attributes.
- Make `Encounter.scene()` return a typed scene object or at least a documented mapping shared with matte/exploration.
- Give chargen, sheet, and item pages the same `destroy()` contract as exploration and combat.
- Align path helpers. Pages compute project root with `parents[3]`; `gui.asset_path()` already exists.
- Keep `ENABLE_TEST_PAGES` off for ordinary play once the intro path is the default again. The flag is currently on.

## Recommended order of work

This follows `planning.md`: validate the current loop, then harden demonstrated failures, then add the next slice. The review adds only the structural work needed to keep later slices from thickening the hubs.

1. **Reconcile docs with current behavior** for encounters, map objects, and the readme. Stale docs are already causing conflicting trap descriptions.
2. **Play and test the current room**, as the plan asks. Record inventory, shop, trap, treasure, door, and resume failures before refactoring UI.
3. **Fix demonstrated correctness bugs** that the plan and this review both name: inventory moves/transfers, chargen completion and class tables, character-sheet mutation, and any playtest blockers.
4. **Extract duplicated adventure routing** out of `MasterFSM` into a small command helper. Keep the FSM as the page switcher.
5. **Introduce session map lookup** and one inventory type before a second room or combat state is added.
6. **Split encounter loading from encounter runtime** when the next encounter kind is implemented, and load data at startup.
7. **Add combat state to the session**, then let `CombatPage` render it. Do not grow rules inside the combat page.
8. **Add save/load** only after session fields and inventory identity are stable enough to serialize.

Avoid, unless a concrete failure demands them:

- A second layout framework or visual editor
- Generic repositories before persistence or a second area needs them
- A page-inheritance cleanup of matte/exploration for its own sake
- Rewriting the drama-dice generator or stone shader for style

## File-level summary

| File | Lines | Role | Review note |
| --- | ---: | --- | --- |
| `src/master_fsm.py` | 768 | Navigation, routing, test sessions | Split routing and fixtures out. |
| `src/rules/encounters.py` | 800 | Load, validate, resolve encounters | Split loader from runtime. |
| `src/tools/generate_drama_dice.py` | 842 | Dice asset pipeline | Keep as a tool; already cohesive. |
| `src/ui/pages/exploration_page.py` | 542 | Room view + scene mixin | Move mixin/shader to a scene module; drop first-room hardcoding. |
| `src/ui/pages/combat_page.py` | 538 | Combat test presentation | Keep presentation-only until combat state exists. |
| `src/ui/pages/chargen_page.py` | 519 | Character creation UI and flow | Move remaining chargen rules out; validate Next. |
| `src/ui/pages/matte_menu_page.py` | 434 | Adventure chrome | Shared and useful; formalize sheet overlay teardown. |
| `src/ui/gui.py` | 393 | Theme and shared widgets | Keep; public viewport accessors would help pages. |
| `src/ui/pages/item_management_page.py` | 369 | Items, treasure, shops | Split modes or push remaining transactions into rules. |
| `src/ui/layout.py` | 344 | XML DirectGUI loader | Keep as the UI authoring boundary. |
| `src/model/world_map.py` | 294 | Map model and loader | Keep; generalize path lookup later. |
| `src/model/pcclass.py` | 253 | Class tables and requirements | Data-heavy; fix XP/alignment/prime-req checks. |
| `src/rules/combat_spawning.py` | 249 | Tactical placement | Keep independent of combat rules. |
| `src/ui/pages/character_sheet_page.py` | 230 | Character sheet | Stop mutating saves while rendering. |
| `src/rules/adventure.py` | 214 | Exploration commands | Session map lookup and one door path. |
| `src/ui/drama_roll_dialog.py` | 213 | Drama-roll modal | Fine as a modal; keep roll rules outside. |
| `src/ui/viewport.py` | 191 | 3D UI viewport | Keep; expose camera/buffer cleanly. |
| `src/rules/encumbrance_rules.py` | 188 | Weight and movement | Collapse item shapes; pick table authority. |
| `src/rules/ability_rules.py` | 167 | Ability modifiers | Keep as the rules style guide. |
| `src/rules/combat_rules.py` | 160 | THAC0 and saves | Reuse for combat; share dice helper. |
| `src/rules/commerce.py` | 153 | Gold and shops | Keep; good transaction style. |
| Remaining pages, model, rules, tools, tests | — | Supporting code | Mostly sized well; finish migrations and lifetime contracts. |

## Closing judgment

The project has a workable architecture and a real risk of losing it through accumulation. The XML loader, map validator, commerce rules, combat placement, and Panda-free rules layer show that later agents can still add features cleanly. `MasterFSM`, `encounters.py`, chargen, inventory dual-representation, and first-room hardcoding are the places where new work currently takes the shortest path and leaves a longer path for the next change.

Keep new features on the existing rails: data in JSON, state on the session, decisions in rules, widgets in XML/pages, and navigation in the FSM. When a change needs a new branch in `MasterFSM` or another `if area_id == FIRST_ROOM_ID`, that is the signal to extend the shared command or lookup instead of adding another special case.
