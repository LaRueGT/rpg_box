# Dice

`src/rules/dice.py` owns every roll in the game. Rules, models, UI, and FSM
code call it instead of importing `random`; `tests/test_dice.py` enforces this.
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
| Art and sound variation | `variant_number(count)`, `pick_variant(options)` |

`DIE_SIDES` lists the named dice. Comparisons are `above`, `below`, `at_least`
(the default), and `at_most`.

Other rules decide what to roll and what a result means. For example,
`leveling_rules` decides that characters of level 3 or lower reroll a 1 on hit
dice, and `dice.roll_with_reroll` performs the reroll. Add new dice mechanics
to `rules/dice.py`.

## Deterministic rolls

Gameplay rolls take an optional `roll_die(low, high)` callable, and
`check_chance` takes an optional `roll_chance()` callable. Results outside the
die's range raise `ValueError`. To control rolls made deep in a call chain,
replace `dice.default_roll_die` or `dice.default_roll_chance` in a test.

Art and sound variants use a separate generator, so drawing the UI never
consumes gameplay rolls.
