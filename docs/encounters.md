# Encounters

Encounters and treasure tables are authored in `data/encounters/encounters.json`.
`load_encounters(path)` in `src/rules/encounter_data.py` validates the file and
returns the encounter and treasure-table dictionaries. That module's
`ENCOUNTERS` and `TREASURE_TABLES` are loaded when it is imported. The loader
rejects unknown fields.

## Triggers

An encounter starts in one of these ways:

- **Cell entry.** Set a cell's `encounter_id` in `data/maps/first_room.json`.
  The encounter is tried each time the party moves into that cell. Teleporting
  into the cell does not try it.
- **Exterior doorway.** Set `encounter_id` on an exterior `doorway` boundary.
  Moving toward the doorway tries the encounter and leaves the party in place.
  If the encounter does not start, for example because its ID is unknown or its
  chance check fails, nothing happens. The loader accepts `encounter_id` on an
  interior doorway, but movement ignores it there.
- **Search.** A floor, wall, or object discovery can name an encounter. See
  `docs/map_object_placement.md`.
- **Adventure entry.** `entrance_door` starts when the party begins or resumes
  adventuring at `dungeon_entrance`, and again after a choice or an item screen
  leaves the party there.

`enter_encounter` does nothing when the ID is unknown or another encounter is
already active. Unknown map IDs are treated as reserved content and are not
reported at load time. A `once` encounter does not start again after it has been
completed, unless a repeatable search discovery reopens it. `chance` is checked
after those conditions.

## Encounter fields

Each encounter requires `id`, `name`, `art`, and `text`. `art` is an image path
relative to the project root.

| Field | Default | Meaning |
| --- | --- | --- |
| `subtype` | `generic` | `generic`, `treasure`, `shop`, `character`, `combat`, `trap`, or `drama_roll` |
| `once` | `false` | Block retriggering after completion |
| `chance` | `1` | Probability from 0 to 1 that the encounter starts |
| `choices` | one `resolve` choice | At least one choice, each with a unique `value` |
| `saving_throw_damage` | none | Damage applied on entry |
| `shop` | none | Required for, and limited to, the `shop` subtype |
| `drama_roll` | none | Required for, and limited to, the `drama_roll` subtype |

Effects determine behavior on any subtype. `open_shop` needs a `shop`
definition, so in practice only shop encounters can use it. Drama-roll
encounters finish through their roll and ignore `choices`.

An active encounter remains pending if the player presses `Esc` to return to the
main menu, and resuming shows it again without repeating entry effects. The
drama-roll dialog blocks `Esc`. Resolving an encounter preserves location and
facing unless an effect changes them. Encounter state is currently in memory
only, like the rest of the adventure session.

## Saving-throw damage

An encounter's optional `saving_throw_damage` (`saving_throw`, `sides`, and
optional `count` and `modifier`) applies on entry for any subtype.
`saving_throw` is `death_poison`, `wands`, `paralysis_petrify`, `breath`, or
`spells_rods_staves`. The lowest possible damage cannot be negative.

Each party member rolls 1d20 and succeeds on a roll equal to or above that
saving throw. Success avoids the damage. On a failure, damage is rolled
separately for that member. A member without a saving-throw target uses 20.

`rocks_fall` uses a paralysis/petrify save and 1d4 damage. It does not trigger
again after it is resolved. The individual results appear below the encounter
text and stay in the exploration text until the party moves or another
encounter starts. Damage reduces current HP to a minimum of zero; death and
recovery rules are not yet implemented.

## Doors

The first-room exit uses `room_exit` on its doorway boundary. The initial
entrance uses `entrance_door`. Both are repeatable. `entrance_door` has one
choice, which teleports the party to `(2, 1)` facing north and sets the
`first_room_entered` flag. `room_exit` offers a choice that teleports back to
`dungeon_entrance` and one that leaves the party in place.

`adventure.apply_choice()` keeps an older entry and exit path. Test Pages uses
its entry, which follows the map's `start`. Its exit is offered only for an
exterior doorway without an `encounter_id`, and the server accepts it only
while the party faces that doorway.

## Choices and effects

Choices have `label`, `value`, optional `effects`, and optional `roll`. Rolls
have `sides`, optional `count` (default 1), `modifier` (default 0), and `outcomes`
with inclusive `minimum`, `maximum`, and optional `effects`; outcomes must cover
every possible total exactly once. Here and elsewhere in encounter data, `sides`
is at least 2 and `count` is at least 1.

| `type` | Fields | Supported |
| --- | --- | --- |
| `teleport` | `area_id`, `position`, optional `facing` | Yes |
| `set_flag` | `name`, optional boolean `value` (default `true`) | Yes |
| `open_treasure` | `table_id` | Yes |
| `open_shop` | none; uses the encounter's `shop` | Yes |
| `damage` | `target`, `amount` | No |
| `item_reward` | `item_id`, `target`, optional `quantity` | No |
| `recruit` | `character_id` | No |
| `combat` | `combat_id` | No; see `docs/combat.md` for the separate test view |

Teleport `facing` is optional for compatibility; if omitted, the current facing
is preserved. When supplied it must be `north`, `east`, `south`, or `west`.
In Python, `Teleport(area_id, position, facing=None)` has the same behavior.
Teleport destinations are not checked against map data. `first_room` opens
exploration, and any other area opens a matte scene.

Flags are stored in `session.event_flags`. No encounter or route reads them yet.

`choice_effects` evaluates a choice without applying it; direct effects precede
the selected roll outcome's effects.

`resolve_encounter` evaluates the chosen branch, checks all its effects are
supported, prepares shop and treasure effects, then applies effects and completes
the encounter. It returns `False` for an unknown choice. `teleport` and
`set_flag` apply in authored order before the other effects. Invalid rolls leave
session state unchanged. `Damage`, `ItemReward`, `Recruit`, and `Combat` load
successfully but raise `NotImplementedError` when chosen, before any effects or
treasure rolls are applied. The server logs that error and rejects the choice, so keep
these effects out of playable content. A choice branch's own dice must be rolled
to select the branch before unsupported effects can be detected.

## Treasure

Treasure tables have an `id` and `entries`. Each entry has an `item` using the
`Item` constructor fields (only `name` is required) and a dice specification
(`sides`, optional `count` and `modifier`, inclusive `minimum` and `maximum`).
Each entry rolls independently; matching entries produce fresh `Item` instances.
`roll_treasure(table_id, roll_die)` evaluates a table without applying it.
`choice_effects` returns `OpenTreasure` unchanged and does not roll the table.

A treasure effect sets `session.pending_treasure` to the resulting list,
including an empty list. `None` means no pending distribution. `adventure_flow.py`
reports the distribution phase whenever the field is not `None`, retains the list
during resume, and sets it to `None` only after distribution. Opening another treasure
while it is non-`None` raises `ValueError` without changing the session.

For a `once` encounter, the same list is also kept in
`session.treasure_contents`. Reopening that encounter through a repeatable
search shows whatever is left and does not reroll. Repeatable encounters roll
again each time.

The treasure screen supports party selection, taking items, pooling unequipped
items and gold, and sharing pooled gold within carrying limits. Pooled items
join the treasure list. `Leave remaining` or `Esc` ends distribution. Items left
behind stay in a `once` encounter's contents and are lost for a repeatable one.
The screen has no route to the main menu; if a pending distribution does exist
when adventuring resumes, the server reopens it.

## Shops

A shop encounter supplies `shop`: `stock` is a list of Item constructor fields,
`funds` is the available gold (omitted for unlimited funds), `buys` is a list of
item types (omitted to accept all types), and `appraisal_fee` enables paid item
identification when present. Its choice uses an `open_shop` effect. Stock is
unlimited, and items are bought and sold at their `gold_value`, which must be a
whole number for stock and for any transaction. Purchases, sales, and appraisal
update the shop's funds, which persist for the adventure session. Pooling gold
in a shop moves it to the selected member, and `Share gold` divides it again.

Magic items can be authored with `magical: true` and `identified: false`.
Appraisal sets `identified`, but the item screen does not yet use either field
to hide names. The server sends prices only for shop stock and reveals an
owned item's value through appraisal.

`src/rules/inventory_rules.py` holds the take, equip, drop, give, trade, pool,
and share actions behind the item screen.

## Drama rolls

`docs/drama_dice_assets.md` describes the `drama_roll` fields. In the first room
the dialog opens over the exploration view; elsewhere it opens over a matte
scene. Movement, turning, and `Esc` are blocked while it is open.

`roll_drama_encounter` rolls once and stores the result in
`session.drama_roll_result`. Later calls return that result, and a dialog
reopened after an interruption shows it again. `complete_drama_encounter`
writes the result and outcome to `session.encounter_report` and completes the
encounter. Success and failure have no other effect yet.

## Authored encounters

| ID | Trigger | Subtype | Repeats |
| --- | --- | --- | --- |
| `entrance_door` | Adventuring at `dungeon_entrance` | `generic` | Yes |
| `room_exit` | South doorway at `(2, 1)` | `generic` | Yes |
| `test_guard` | Enter `(2, 3)` | `generic` | No |
| `first_room_treasure` | Search the chest at `(3, 6)` | `treasure` | Reopens through search |
| `rocks_fall` | Enter `(2, 9)` | `trap` | No |
| `market_shop` | Enter `(3, 12)` | `shop` | Yes |
| `test_coinflip`, `test_d4`, `test_d6`, `test_d8`, `test_d10`, `test_d12`, `test_d20`, `test_percentile` | Enter the cells around `(2, 17)` | `drama_roll` | Yes |

The chest always holds a dagger, plus a gem on 5–6 on a d6. The market stall
sells food rations, has unlimited funds, buys every item type, and offers no
appraisal. All eight drama-roll tests reveal their target and use `above`.

## Code layout

All encounter rolls and chance checks go through `src/rules/dice.py`; see
`docs/dice.md`.

- `src/model/encounter.py` holds the encounter, choice, effect, treasure, and
  drama-roll definitions. `src/model/shop.py` holds shop definitions and state.
- `src/rules/encounter_data.py` loads and validates the JSON.
- `src/rules/encounter_rules.py` provides `enter_encounter` and
  `resolve_encounter`, which hand off to the module for the encounter's subtype.
- `src/rules/encounters/` has one module per subtype, named after it. Each
  defines `SUBTYPE`, `enter`, and `resolve`.
- `src/rules/encounters/shared.py` holds the default entry and resolution
  behavior, `choice_effects`, and the `teleport` and `set_flag` effects.
- `src/rules/adventure.py` triggers encounters from movement and search.
- `src/rules/adventure_flow.py` derives the adventure phase and resumes play
  after an encounter.
- `src/server/` validates requests and sends clients a view of the encounter,
  including its `subtype` (see `docs/client_server.md`).
- `src/adventure_fsm.py` shows the screen for that phase and hosts the
  drama-roll dialog. The client uses the encounter subtype to choose synth
  music; see `docs/audio.md`.

Each remaining effect belongs to one subtype module and runs there whichever
subtype authored it:

| Module | Effects |
| --- | --- |
| `treasure.py` | `open_treasure`, `item_reward` (also `roll_treasure`) |
| `shop.py` | `open_shop` |
| `trap.py` | `damage` (also saving-throw damage on entry) |
| `character.py` | `recruit` |
| `combat.py` | `combat` |

`drama_roll.py` provides `roll_drama_encounter` and `complete_drama_encounter`.

To support an effect, list it in its module's `SUPPORTED_EFFECTS` and handle it
in `prepare_effects`. That function checks and rolls without changing the
session and returns a function that applies the change. To add a subtype, add
its name to `ENCOUNTER_SUBTYPES` in the model, create its module, and register
the module in `ENCOUNTER_TYPES` in `src/rules/encounters/__init__.py`. A module
that owns effects also needs a place in `EFFECT_OWNERS`.
