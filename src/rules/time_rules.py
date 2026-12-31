"""Named time units and the single way to advance the adventure clock.

Movement, searching, and resting cost time. Turning, opening or leaving camp,
and encounter choices are free.
"""

from model.game_session import GameSession


MINUTE = 60
TURN = 10 * MINUTE
HOUR = 60 * MINUTE


def advance_time(session: GameSession, seconds: int) -> None:
    """Move the adventure clock forward by whole seconds."""
    if seconds < 0:
        raise ValueError("time cannot move backward")
    session.elapsed_seconds += seconds


def movement_seconds(feet: int, speed: int) -> int:
    """Return the time to cover a distance at `speed` feet per turn, rounded."""
    seconds = feet * TURN
    return (2 * seconds + speed) // (2 * speed)
