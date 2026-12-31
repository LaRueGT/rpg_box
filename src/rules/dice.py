"""The single source of dice rolls and other randomness in the game.

Rules and UI call these functions instead of using `random` themselves.
Gameplay rolls accept an optional `roll_die(low, high)` callable, and chance
checks an optional `roll_chance()` callable returning a float in [0, 1), so
callers and tests can supply deterministic results.
"""

from collections.abc import Callable, Collection, Iterable, Sequence
from dataclasses import dataclass
import operator
import random
from typing import Protocol


type RollDie = Callable[[int, int], int]
type RollChance = Callable[[], float]

# Looked up on every roll, so replacing these affects all default rolls.
default_roll_die: RollDie = random.randint
default_roll_chance: RollChance = random.random

# Art and sound variation never consumes gameplay rolls.
_variant_source = random.Random()

DIE_SIDES = {
    "coinflip": 2,
    "d4": 4,
    "d6": 6,
    "d8": 8,
    "d10": 10,
    "d12": 12,
    "d20": 20,
    "percentile": 100,
}

COIN_SIDES = {1: "heads", 2: "tails"}

_COMPARISONS = {
    "above": operator.gt,
    "below": operator.lt,
    "at_least": operator.ge,
    "at_most": operator.le,
}


class RollRange(Protocol):
    @property
    def minimum(self) -> int: ...

    @property
    def maximum(self) -> int: ...


@dataclass(frozen=True)
class CheckResult:
    """A single die rolled against a target number."""

    value: int
    target: float
    success: bool


@dataclass(frozen=True)
class PercentileRoll:
    """Two d10s read together as a result from 1 to 100."""

    tens: int  # 0, 10, ... 90
    ones_face: int  # 1 to 10; the 10 face counts as 0
    value: int


def _checked(source: RollDie, sides: int) -> int:
    if sides < 1:
        raise ValueError("A die needs at least one side")
    value = source(1, sides)
    if type(value) is not int or not 1 <= value <= sides:
        raise ValueError("Die result outside its range")
    return value


def roll_one(sides: int, roll_die: RollDie | None = None) -> int:
    """Roll a single die."""
    return _checked(roll_die or default_roll_die, sides)


def roll_each(
    num_dice: int, sides: int, roll_die: RollDie | None = None
) -> tuple[int, ...]:
    """Roll several dice and return each result."""
    if num_dice < 0:
        raise ValueError("The number of dice cannot be negative")
    return tuple(roll_one(sides, roll_die) for _ in range(num_dice))


def roll(
    num_dice: int, sides: int, modifier: int = 0, roll_die: RollDie | None = None
) -> int:
    """Roll `num_dice`d`sides` and return the total plus `modifier`."""
    return sum(roll_each(num_dice, sides, roll_die)) + modifier


def roll_with_reroll(
    sides: int, reroll_on: Collection[int] = (1,), roll_die: RollDie | None = None
) -> int:
    """Roll one die, rerolling once if the first result is in `reroll_on`."""
    value = roll_one(sides, roll_die)
    return roll_one(sides, roll_die) if value in reroll_on else value


def roll_between(low: int, high: int, roll_die: RollDie | None = None) -> int:
    """Roll an integer in the inclusive range `low` to `high`."""
    if high < low:
        raise ValueError("Roll range is empty")
    return low - 1 + roll_one(high - low + 1, roll_die)


def choose[T](options: Sequence[T], roll_die: RollDie | None = None) -> T:
    """Pick one option by rolling a die with one side per option."""
    if not options:
        raise ValueError("Cannot choose from an empty sequence")
    return options[roll_one(len(options), roll_die) - 1]


def check_chance(probability: float, roll_chance: RollChance | None = None) -> bool:
    """Succeed with the given probability; 0 and 1 never consume a roll."""
    if probability >= 1:
        return True
    if probability <= 0:
        return False
    return (roll_chance or default_roll_chance)() < probability


def succeeds(value: float, target: float, comparison: str = "at_least") -> bool:
    """Compare a result with a target: above, below, at_least, or at_most."""
    if comparison not in _COMPARISONS:
        raise ValueError(f"unknown roll comparison: {comparison}")
    return _COMPARISONS[comparison](value, target)


def roll_check(
    sides: int,
    target: float,
    comparison: str = "at_least",
    roll_die: RollDie | None = None,
) -> CheckResult:
    """Roll one die against a target number."""
    value = roll_one(sides, roll_die)
    return CheckResult(value, target, succeeds(value, target, comparison))


def roll_save(target: int, roll_die: RollDie | None = None) -> CheckResult:
    """Roll 1d20 for a saving throw, succeeding on the target or higher."""
    return roll_check(20, target, "at_least", roll_die)


def in_range(value: int, minimum: int, maximum: int) -> bool:
    """Report whether a result falls in an inclusive table range."""
    return minimum <= value <= maximum


def find_outcome[R: RollRange](value: int, outcomes: Iterable[R]) -> R:
    """Return the table entry whose inclusive range contains `value`."""
    for outcome in outcomes:
        if in_range(value, outcome.minimum, outcome.maximum):
            return outcome
    raise ValueError(f"No outcome covers roll {value}")


def flip_coin(roll_die: RollDie | None = None) -> int:
    """Flip a coin: 1 is heads and 2 is tails."""
    return roll_one(DIE_SIDES["coinflip"], roll_die)


def coin_side(value: int) -> str:
    """Return "heads" or "tails" for a coin result."""
    if value not in COIN_SIDES:
        raise ValueError("Coin results must be 1 (heads) or 2 (tails)")
    return COIN_SIDES[value]


def percentile_faces(value: int) -> tuple[int, int]:
    """Return the tens and ones faces that show a 1-100 result."""
    if not 1 <= value <= 100:
        raise ValueError("Percentile results must be between 1 and 100")
    tens = 0 if value == 100 else value // 10 * 10
    ones_face = value % 10 or 10
    return tens, ones_face


def roll_percentile(roll_die: RollDie | None = None) -> PercentileRoll:
    """Roll a tens d10 and a ones d10; 00 and 0 together make 100."""
    tens = (roll_one(10, roll_die) - 1) * 10
    ones_face = roll_one(10, roll_die)
    value = tens + ones_face % 10 or 100
    return PercentileRoll(tens, ones_face, value)


def variant_number(count: int) -> int:
    """Pick a one-based art or sound variant."""
    return _checked(_variant_source.randint, count)


def pick_variant[T](options: Sequence[T]) -> T:
    """Pick one art or sound variant."""
    if not options:
        raise ValueError("Cannot choose from an empty sequence")
    return options[variant_number(len(options)) - 1]
