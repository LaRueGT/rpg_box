"""Drama-roll encounters, which finish through a roll instead of a choice."""

from random import randint

from model.encounter import DRAMA_DIE_SIDES, DramaRollResult, Encounter
from model.game_session import GameSession
from rules import encounter_data
from rules.dice import roll_checked
from rules.encounters import shared
from rules.encounters.shared import RollDie


SUBTYPE = "drama_roll"


def enter(session: GameSession, encounter: Encounter, roll_die: RollDie) -> None:
    """Run when a drama-roll encounter is triggered."""
    shared.enter(session, encounter, roll_die)


def resolve(
    session: GameSession, encounter: Encounter, choice: object, roll_die: RollDie
) -> bool:
    """Refuse choices; `complete_drama_encounter` finishes these encounters."""
    return False


def roll_drama_encounter(
    session: GameSession,
    encounter_id: str,
    roll_die: RollDie = randint,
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
    maximum = DRAMA_DIE_SIDES[spec.die]
    if spec.die == "percentile":
        tens_roll, ones_roll = roll_checked(roll_die, 10), roll_checked(roll_die, 10)
        tens = (tens_roll - 1) * 10
        ones = ones_roll % 10
        value = tens + ones or 100
        ones_text = "10 (0)" if ones_roll == 10 else str(ones_roll)
        roll_text = f"{tens:02} + {ones_text} = {value}"
    else:
        value = roll_checked(roll_die, maximum)
        roll_text = (
            ("Heads" if value == 1 else "Tails")
            if spec.die == "coinflip"
            else str(value)
        )
    success = value > spec.target if spec.comparison == "above" else value < spec.target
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
