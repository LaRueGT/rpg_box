"""Combat encounters and the `combat` effect.

Authored combat is parsed but cannot run until a session-owned combat
lifecycle exists. To enable it, add `Combat` to `SUPPORTED_EFFECTS` and
define `prepare_effects`, as `shop.py` does for shops.
"""

from model.encounter import Combat, Encounter
from model.game_session import GameSession
from rules.encounters import shared
from rules.dice import RollDie


SUBTYPE = "combat"
EFFECTS = (Combat,)
SUPPORTED_EFFECTS = ()


def enter(session: GameSession, encounter: Encounter, roll_die: RollDie | None) -> None:
    """Run when a combat encounter is triggered."""
    shared.enter(session, encounter, roll_die)


def resolve(
    session: GameSession, encounter: Encounter, choice: object, roll_die: RollDie | None
) -> bool:
    """Resolve the player's choice for a combat encounter."""
    return shared.resolve(session, encounter, choice, roll_die)
