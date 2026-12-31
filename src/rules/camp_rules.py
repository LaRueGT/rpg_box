"""Rules for making camp and resting during exploration.

The party may camp in any cell. Resting always takes eight hours and heals
every party member fully. Two planned changes have a place here:

- `rest_duration()` will scale the rest to the healing the party needs.
- `rest()` will risk an encounter when `is_safe_rest_area()` is false and
  report it through `RestResult.encounter_id`.
"""

from dataclasses import dataclass

from model.game_session import GameSession
from model.party import Party
from model.world_map import MapCell
from rules import adventure, time_rules


REST_SECONDS = 8 * time_rules.HOUR


@dataclass(frozen=True)
class RestResult:
    """Report a finished rest or the encounter that interrupted it."""

    rested: bool = False
    seconds: int = 0
    healed: int = 0
    encounter_id: str | None = None


def _current_cell(session: GameSession) -> MapCell | None:
    world_map = adventure.map_for_session(session)
    return world_map.cell_at(session.position) if world_map is not None else None


def can_camp(session: GameSession) -> bool:
    """Allow camp in any map cell while no encounter is active."""
    return session.active_encounter_id is None and _current_cell(session) is not None


def is_safe_rest_area(session: GameSession) -> bool:
    """Return whether the current cell is authored as a safe place to rest."""
    cell = _current_cell(session)
    return cell is not None and cell.safe_rest


def rest_duration(party: Party) -> int:
    """Return the seconds the party needs to rest."""
    return REST_SECONDS


def rest(session: GameSession) -> RestResult:
    """Pass the rest time on the clock and heal every party member fully."""
    if not can_camp(session):
        return RestResult()
    seconds = rest_duration(session.party)
    time_rules.advance_time(session, seconds)
    healed = 0
    for member in session.party.members:
        healed += member.max_hp - member.current_hp
        member.damage_taken = 0
    return RestResult(rested=True, seconds=seconds, healed=healed)
