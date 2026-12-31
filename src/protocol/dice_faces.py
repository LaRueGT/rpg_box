"""How die results read on their faces, shared by rules and presentation."""

COIN_SIDES = {1: "heads", 2: "tails"}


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
