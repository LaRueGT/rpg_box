"""Entry and choice resolution that the encounter type modules build on.

Choice effects run in the module that owns each effect, whichever subtype
authored the encounter, so a generic encounter can still open treasure.
"""

from collections.abc import Callable
from random import randint

from model.encounter import Choice, Effect, Encounter, SetFlag, Teleport
from model.game_session import GameSession


type RollDie = Callable[[int, int], int]
type ApplyEffects = Callable[[], None]

# General-purpose effects available to every encounter type.
SHARED_EFFECTS = (Teleport, SetFlag)


def _package():
    # Deferred because the type modules import this module.
    from rules import encounters

    return encounters


def enter(session: GameSession, encounter: Encounter, roll_die: RollDie) -> None:
    """Apply entry effects that any subtype may author."""
    if encounter.saving_throw_damage is not None:
        _package().trap.apply_saving_throw_damage(
            session, encounter.saving_throw_damage, roll_die
        )


def complete(session: GameSession, encounter_id: str) -> None:
    """Record an encounter as completed and clear it from the session."""
    session.completed_encounters.add(encounter_id)
    session.active_encounter_id = None


def choice_effects(choice: Choice, roll_die: RollDie = randint) -> tuple[Effect, ...]:
    """Evaluate one choice, returning authored effects without applying them."""
    if choice.roll is None:
        return choice.effects
    roll = choice.roll
    dice = [roll_die(1, roll.sides) for _ in range(roll.count)]
    if any(
        not isinstance(value, int) or not 1 <= value <= roll.sides for value in dice
    ):
        raise ValueError("Die result outside its range")
    total = sum(dice) + roll.modifier
    outcome = next(
        outcome
        for outcome in roll.outcomes
        if outcome.minimum <= total <= outcome.maximum
    )
    return choice.effects + outcome.effects


def resolve(
    session: GameSession, encounter: Encounter, choice: object, roll_die: RollDie
) -> bool:
    """Apply all of a choice's effects, or leave the session unchanged."""
    selected = next((item for item in encounter.choices if item.value == choice), None)
    if selected is None:
        return False
    effects = choice_effects(selected, roll_die)
    owners = _package().EFFECT_OWNERS
    supported = SHARED_EFFECTS + tuple(
        kind for owner in owners for kind in owner.SUPPORTED_EFFECTS
    )
    if any(not isinstance(effect, supported) for effect in effects):
        raise NotImplementedError(
            "Encounter outcome requires an unimplemented effect handler"
        )
    # Check and roll every effect before changing the session.
    pending: list[ApplyEffects] = []
    for owner in owners:
        owned = tuple(
            effect for effect in effects if isinstance(effect, owner.SUPPORTED_EFFECTS)
        )
        if owned:
            pending.append(owner.prepare_effects(session, encounter, owned, roll_die))
    for effect in effects:
        if isinstance(effect, Teleport):
            session.area_id, session.position = effect.area_id, effect.position
            if effect.facing is not None:
                session.facing = effect.facing
        elif isinstance(effect, SetFlag):
            session.event_flags[effect.name] = effect.value
    for apply in pending:
        apply()
    complete(session, encounter.id)
    return True
