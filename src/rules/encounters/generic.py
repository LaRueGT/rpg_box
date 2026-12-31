"""Generic encounters, such as doors and simple story scenes."""

from model.encounter import Encounter
from model.game_session import GameSession
from rules.encounters import shared
from rules.encounters.shared import RollDie


SUBTYPE = "generic"


def enter(session: GameSession, encounter: Encounter, roll_die: RollDie) -> None:
    """Run when a generic encounter is triggered."""
    shared.enter(session, encounter, roll_die)


def resolve(
    session: GameSession, encounter: Encounter, choice: object, roll_die: RollDie
) -> bool:
    """Resolve the player's choice for a generic encounter."""
    return shared.resolve(session, encounter, choice, roll_die)
