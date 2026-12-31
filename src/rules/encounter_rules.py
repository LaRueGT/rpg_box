"""Per-session encounter triggers and resolution.

Each encounter subtype's behavior lives in its own module in
`rules.encounters`.
"""

from model.encounter import Encounter
from model.game_session import GameSession
from rules import dice, encounter_data
from rules.encounters import rules_for
from rules.dice import RollChance, RollDie


def enter_encounter(
    session: GameSession,
    encounter_id: str | None,
    roll: RollChance | None = None,
    *,
    allow_completed: bool = False,
    roll_die: RollDie | None = None,
) -> Encounter | None:
    """Try a cell's encounter on entry; unknown IDs are reserved content."""
    encounter = encounter_data.ENCOUNTERS.get(encounter_id)
    if encounter is None or session.active_encounter_id is not None:
        return None
    if (
        encounter.once
        and encounter.id in session.completed_encounters
        and not allow_completed
    ):
        return None
    if not dice.check_chance(encounter.chance, roll):
        return None
    session.encounter_report = ""
    session.drama_roll_result = None
    rules_for(encounter).enter(session, encounter, roll_die)
    session.active_encounter_id = encounter.id
    return encounter


def resolve_encounter(
    session: GameSession, choice: object, roll_die: RollDie | None = None
) -> bool:
    """Resolve the active encounter through its subtype's rules."""
    encounter = encounter_data.ENCOUNTERS.get(session.active_encounter_id)
    if encounter is None:
        return False
    return rules_for(encounter).resolve(session, encounter, choice, roll_die)
