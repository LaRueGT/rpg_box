"""Decide which phase an adventure is in and how it moves between phases."""

from model.game_session import GameSession
from protocol.views import Phase
from rules import adventure, camp_rules, encounter_data, encounter_rules


def current_phase(session: GameSession) -> Phase:
    """Derive the adventure phase from session state."""
    if session.pending_treasure is not None or session.pending_shop is not None:
        return Phase.DISTRIBUTION
    if session.active_encounter_id:
        encounter = encounter_data.ENCOUNTERS.get(session.active_encounter_id)
        if encounter is not None and encounter.drama_roll is not None:
            return Phase.DRAMA_ROLL
        return Phase.ENCOUNTER
    if adventure.map_for_session(session) is None:
        return Phase.SCENE
    return Phase.CAMP if session.camping else Phase.EXPLORATION


def resume(session: GameSession) -> None:
    """Continue the adventure after entering it or finishing an activity.

    This is the single place to choose what greets the party at the entrance.
    """
    if current_phase(session) is Phase.DISTRIBUTION:
        return
    if (
        session.area_id == adventure.DUNGEON_ENTRANCE_ID
        and session.active_encounter_id is None
    ):
        encounter_rules.enter_encounter(session, adventure.ENTRANCE_DOOR_ENCOUNTER_ID)


def begin(session: GameSession) -> bool:
    """Start or resume adventuring when the party has members."""
    if not session.party.members:
        return False
    resume(session)
    return True


def choose_encounter_option(session: GameSession, choice: str) -> bool:
    if not encounter_rules.resolve_encounter(session, choice):
        return False
    resume(session)
    return True


def finish_distribution(session: GameSession) -> None:
    session.pending_treasure = None
    session.pending_shop = None
    resume(session)


def make_camp(session: GameSession) -> bool:
    if not camp_rules.can_camp(session):
        return False
    session.camping = True
    return True


def rest(session: GameSession) -> camp_rules.RestResult:
    result = camp_rules.rest(session)
    if result.encounter_id is not None:
        session.camping = False
    return result


def break_camp(session: GameSession) -> None:
    session.camping = False
