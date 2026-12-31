"""Random choice among interchangeable art and sound variants.

This generator is cosmetic. Gameplay randomness belongs to the server.
"""

from collections.abc import Sequence
import random


_source = random.Random()


def variant_number(count: int) -> int:
    """Pick a one-based art or sound variant."""
    if count < 1:
        raise ValueError("At least one variant is needed")
    return _source.randint(1, count)


def pick_variant[T](options: Sequence[T]) -> T:
    """Pick one art or sound variant."""
    if not options:
        raise ValueError("Cannot choose from an empty sequence")
    return options[variant_number(len(options)) - 1]
