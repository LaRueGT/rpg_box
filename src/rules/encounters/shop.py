"""Shop encounters and the `open_shop` effect.

Buying, selling, and appraisal live in `rules.commerce`.
"""

from model.encounter import Encounter, OpenShop
from model.game_session import GameSession
from model.shop import ShopState
from rules.encounters import shared
from rules.dice import RollDie
from rules.encounters.shared import ApplyEffects


SUBTYPE = "shop"
EFFECTS = (OpenShop,)
SUPPORTED_EFFECTS = (OpenShop,)


def enter(session: GameSession, encounter: Encounter, roll_die: RollDie | None) -> None:
    """Run when a shop encounter is triggered."""
    shared.enter(session, encounter, roll_die)


def resolve(
    session: GameSession, encounter: Encounter, choice: object, roll_die: RollDie | None
) -> bool:
    """Resolve the player's choice for a shop encounter."""
    return shared.resolve(session, encounter, choice, roll_die)


def prepare_effects(
    session: GameSession, encounter: Encounter, effects: tuple, roll_die: RollDie | None
) -> ApplyEffects:
    """Open the encounter's shop, keeping its state between visits."""
    definition = encounter.shop
    if session.pending_shop is not None or definition is None:
        raise ValueError("Cannot open shop")

    def apply():
        if encounter.id not in session.shop_states:
            session.shop_states[encounter.id] = ShopState.create(definition)
        session.pending_shop = encounter.id

    return apply
