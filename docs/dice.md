# Dice

`src/rules/dice.py` owns every gameplay roll, on the server side. Rules and
models call it instead of importing `random`; `tests/test_dice.py` enforces this.
Asset generators in `src/tools/` keep their own seeded generators.

| Need | Function |
| --- | --- |
| Total of `NdS+M` | `roll(num_dice, sides, modifier)` |
| One die, or each die separately | `roll_one(sides)`, `roll_each(num_dice, sides)` |
| Reroll a result once | `roll_with_reroll(sides, reroll_on)` |
| Integer in a range, or one of several options | `roll_between(low, high)`, `choose(options)` |
| Probability from 0 to 1 | `check_chance(probability)` |
| Compare with a target | `succeeds(value, target, comparison)`, `roll_check(...)` |
| Saving throw on 1d20 | `roll_save(target)` |
| Table ranges | `in_range(value, minimum, maximum)`, `find_outcome(value, outcomes)` |
| Coin and percentile dice | `flip_coin()`, `coin_side(value)`, `roll_percentile()`, `percentile_faces(value)` |

`DIE_SIDES` lists the named dice: `coinflip`, `d4`, `d6`, `d8`, `d10`, `d12`,
`d20`, and `percentile`. Comparisons are `above`, `below`, `at_least` (the
default), and `at_most`. `roll_save` succeeds on the target or higher, with no
automatic result for a natural 1 or 20. `check_chance` does not consume a roll
when the probability is 0 or 1.

Other rules decide what to roll and what a result means. For example,
`leveling_rules` decides that characters of level 3 or lower reroll a 1 on hit
dice, and `dice.roll_with_reroll` performs the reroll. Add new dice mechanics
to `rules/dice.py`.

## Deterministic rolls

Gameplay rolls take an optional `roll_die(low, high)` callable, and
`check_chance` takes an optional `roll_chance()` callable returning a float in
`[0, 1)`. `roll_die` results that are not integers inside the die's range raise
`ValueError`. `roll_between` and `choose` call `roll_die(1, n)` and map the
result onto the range or options. To control rolls made deep in a call chain,
replace `dice.default_roll_die` or `dice.default_roll_chance` in a test.

`coin_side` and `percentile_faces` are defined in `src/protocol/dice_faces.py`
so the client can share them. Art and sound variants use their own client-side
generator in `src/ui/variants.py` (`variant_number(count)`,
`pick_variant(options)`), so drawing the UI never consumes gameplay rolls.
Combat initiative is a gameplay roll and goes through `dice.py`. Synth music
and synth effects are authored MIDI cues, not dice rolls; see `docs/audio.md`
and `docs/synthesizer.md`.
