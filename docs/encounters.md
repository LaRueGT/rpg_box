# Encounters

Place an encounter by setting a cell's `encounter_id` in a map to a key in
`ENCOUNTERS` in `src/rules/encounters.py`. Each definition has a stable string ID,
display name, art path, and text. Set `once=True` to allow one resolution per
session; otherwise it can recur on each entry. `chance` is the probability of
triggering on each entry, from `0` to `1` (the default is always). Unknown IDs
are reserved and do not trigger, such as the unfinished chest encounter.

An active encounter remains pending if the player leaves for the main menu.
Resolving it returns to the same cell and facing. Encounter state is currently
in memory only, like the rest of the adventure session.