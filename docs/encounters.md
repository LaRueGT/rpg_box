# Encounters

Place an encounter by setting a cell's or doorway's `encounter_id` to an ID in
`data/encounters/encounters.json`. `load_encounters(path)` validates and returns
the encounter and treasure-table dictionaries; `ENCOUNTERS` and `TREASURE_TABLES`
are loaded at startup. Each encounter has `id`, `name`, `art`, `text`, optional
`subtype` (`generic`, `treasure`, `shop`, `character`, `combat`, or `trap`), `once`,
`chance`, and `choices`. Subtypes are descriptive; effects determine behavior,
except for the specific entry-triggered `rocks_fall` encounter described below.
`once` defaults to false and `chance` defaults to 1. Unknown map IDs do not trigger.

An active encounter remains pending if the player leaves for the main menu.
Resolving it preserves location and facing unless an effect changes them.
Encounter state is currently in memory only, like the rest of the adventure session.

On entry, `rocks_fall` independently gives each party member a 50% chance of
being targeted. Each targeted member faces a 1d20 attack against their equipped
descending armor class, using THAC0 19 (a roll of 1 misses and 20 hits).
Each struck member rolls 1d20 against their breath saving throw
and takes 1d6 damage, halved and rounded down on a successful save. A member
without a saving-throw target uses 20. The encounter reports the individual
results and does not trigger again after it is resolved. Damage reduces current
HP to a minimum of zero; death and recovery rules are not yet implemented.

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