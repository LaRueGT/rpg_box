import random

def roll(num_dice, sides) -> int:
    roll_sum = 0
    for dice_index in range(num_dice):
        roll_sum += random.randint(1, sides)
    return roll_sum


def roll_checked(roll_die, sides: int) -> int:
    """Roll one die with an injected roller and reject impossible results."""
    value = roll_die(1, sides)
    if type(value) is not int or not 1 <= value <= sides:
        raise ValueError("Die result outside its range")
    return value
