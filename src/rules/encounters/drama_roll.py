"""Drama-roll encounters, which finish through a roll instead of a choice."""

from model.encounter import DramaRollResult, Encounter
from model.game_session import GameSession
from rules import dice, encounter_data
from rules.encounters import shared
from rules.dice import RollDie


SUBTYPE = "drama_roll"


def enter(session: GameSession, encounter: Encounter, roll_die: RollDie | None) -> None:
    """Run when a drama-roll encounter is triggered."""
    shared.enter(session, encounter, roll_die)


def resolve(
    session: GameSession, encounter: Encounter, choice: object, roll_die: RollDie | None
) -> bool:
    """Refuse choices; `complete_drama_encounter` finishes these encounters."""
    return False


def roll_drama_encounter(
    session: GameSession,
    encounter_id: str,
    roll_die: RollDie | None = None,
) -> DramaRollResult:
    """Roll an active drama encounter once and retain its result in the session."""
    encounter = encounter_data.ENCOUNTERS.get(encounter_id)
    if (
        session.active_encounter_id != encounter_id
        or encounter is None
        or encounter.drama_roll is None
    ):
        raise ValueError("drama encounter is not active")
    if session.drama_roll_result is not None:
        if not isinstance(session.drama_roll_result, DramaRollResult):
            raise ValueError("invalid saved drama roll result")
        return session.drama_roll_result

    spec = encounter.drama_roll
    maximum = dice.DIE_SIDES[spec.die]
    if spec.die == "percentile":
        percentile = dice.roll_percentile(roll_die)
        value = percentile.value
        ones_text = (
            "10 (0)" if percentile.ones_face == 10 else str(percentile.ones_face)
        )
        roll_text = f"{percentile.tens:02} + {ones_text} = {value}"
    elif spec.die == "coinflip":
        value = dice.flip_coin(roll_die)
        roll_text = dice.coin_side(value).title()
    else:
        value = dice.roll_one(maximum, roll_die)
        roll_text = str(value)
    success = dice.succeeds(value, spec.target, spec.comparison)
    result = DramaRollResult(
        spec.die,
        value,
        maximum,
        spec.target,
        spec.comparison,
        spec.reveal_target,
        success,
        roll_text,
    )
    session.drama_roll_result = result
    return result


def complete_drama_encounter(session: GameSession, encounter_id: str) -> bool:
    """Finish a drama encounter after its retained result has been shown."""
    encounter = encounter_data.ENCOUNTERS.get(encounter_id)
    result = session.drama_roll_result
    if (
        session.active_encounter_id != encounter_id
        or encounter is None
        or encounter.drama_roll is None
        or not isinstance(result, DramaRollResult)
    ):
        return False
    outcome = "Success" if result.success else "Failure"
    session.encounter_report = f"{result.roll_text}. {outcome}."
    shared.complete(session, encounter_id)
    session.drama_roll_result = None
    return True
