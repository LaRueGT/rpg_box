# Encounters

Place an encounter by setting a cell's or doorway's `encounter_id` to an ID in
`data/encounters/encounters.json`. `load_encounters(path)` in
`src/rules/encounter_data.py` validates and returns the encounter and
treasure-table dictionaries; that module's `ENCOUNTERS` and `TREASURE_TABLES`
are loaded when it is imported. Each encounter has `id`, `name`, `art`, `text`,
optional `subtype` (`generic`, `treasure`, `shop`, `character`, `combat`, `trap`,
or `drama_roll`), `once`, `chance`, and `choices`. Effects determine behavior on
any subtype. `shop` and `drama_roll` encounters require their matching
definition, and drama-roll encounters finish through their roll instead of a
choice. `once` defaults to false and `chance` defaults to 1. Unknown map IDs do
not trigger.

An active encounter remains pending if the player leaves for the main menu.
Resolving it preserves location and facing unless an effect changes them.
Encounter state is currently in memory only, like the rest of the adventure session.

An encounter's optional `saving_throw_damage` (`saving_throw`, `sides`, and
optional `count` and `modifier`) applies on entry. Each party member rolls 1d20
against that saving throw and takes the configured damage on a failure. A member
without a saving-throw target uses 20. `rocks_fall` uses a paralysis/petrify
save and 1d4 damage. The encounter reports the individual results and does not
trigger again after it is resolved. Damage reduces current HP to a minimum of
zero; death and recovery rules are not yet implemented.

Doorways can also specify an `encounter_id` on their boundary; the first-room
exit uses `room_exit`. The initial entrance uses `entrance_door`. These are
repeatable encounters with choices that teleport the party or leave it in place.

Choices have `label`, `value`, optional `effects`, and optional `roll`. Rolls
have `sides`, optional `count` (default 1), `modifier` (default 0), and `outcomes`
with inclusive `minimum`, `maximum`, and optional `effects`; outcomes must cover
every possible total exactly once. Effects use a `type`: `teleport` (`area_id`,
`position`, `facing`), `set_flag` (`name`, optional `value`), `open_treasure`
(`table_id`), `damage` (`target`, `amount`), `item_reward` (`item_id`, `target`,
optional `quantity`), `recruit` (`character_id`), `combat` (`combat_id`), or
`open_shop` (using the encounter's `shop` definition).
Teleport `facing` is optional for compatibility; if omitted, the current facing
is preserved. When supplied it must be `north`, `east`, `south`, or `west`.
In Python, `Teleport(area_id, position, facing=None)` has the same behavior.
`choice_effects` evaluates a choice without applying it; direct effects precede
the selected roll outcome's effects.

Treasure tables have an `id` and `entries`. Each entry has an `item` using the
`Item` constructor fields and a dice specification (`sides`, optional `count`
and `modifier`, inclusive `minimum` and `maximum`). Each entry rolls independently;
matching entries produce fresh `Item` instances. `roll_treasure(table_id, roll_die)`
evaluates a table without applying it. `choice_effects` returns `OpenTreasure`
unchanged and does not roll the table.

`resolve_encounter` evaluates the chosen branch, checks all its effects are
supported, rolls each treasure table once, then applies effects and completes the
encounter. A treasure effect sets `session.pending_treasure` to the resulting list,
including an empty list. `None` means no pending distribution. The caller should
route to distribution whenever the field is not `None`, retain the list during
resume, and set it to `None` only after distribution. Opening another treasure
while it is non-`None` raises `ValueError` without changing the session. Invalid
rolls likewise leave session state unchanged. `Damage`, `ItemReward`, `Recruit`,
and `Combat` remain unsupported and raise `NotImplementedError` before any effects
or treasure rolls are applied. A choice branch's own dice must be rolled to select
the branch before unsupported effects can be detected.

The treasure screen supports party selection, taking items, pooling unequipped
items and gold, and sharing pooled gold within carrying limits. Leaving abandons
remaining treasure; returning to the main menu preserves it for resume.

A shop encounter supplies `shop`: `stock` is a list of Item constructor fields,
`funds` is the available gold (omitted for unlimited funds), `buys` is a list of
item types (omitted to accept all types), and `appraisal_fee` enables paid item
identification when present. Its choice uses an `open_shop` effect. Stock is
unlimited; purchases, sales, and appraisal update the shop's funds, which persist
for the adventure session. Pooling gold in a shop moves it to the selected member.
Magic items can be authored with `magical: true` and `identified: false`.

## Code layout

All encounter rolls and chance checks go through `src/rules/dice.py`; see
`docs/dice.md`.

- `src/model/encounter.py` holds the encounter, choice, effect, treasure, and
  drama-roll definitions.
- `src/rules/encounter_data.py` loads and validates the JSON.
- `src/rules/encounter_rules.py` provides `enter_encounter` and
  `resolve_encounter`, which hand off to the module for the encounter's subtype.
- `src/rules/encounters/` has one module per subtype, named after it. Each
  defines `enter` and `resolve`.
- `src/rules/encounters/shared.py` holds the default entry and resolution
  behavior, `choice_effects`, and the `teleport` and `set_flag` effects.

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
the module in `src/rules/encounters/__init__.py`.
