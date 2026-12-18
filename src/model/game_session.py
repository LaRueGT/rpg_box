"""Runtime state for a single adventure."""

from dataclasses import dataclass, field

from model.party import Party
from model.item import Item


@dataclass
class GameSession:
    """Keep the party's current adventure location and event flags together."""

    party: Party
    area_id: str = "dungeon_entrance"
    position: tuple[int, int] = (0, 0)
    facing: str = "north"
    event_flags: dict[str, bool] = field(default_factory=dict)
    active_encounter_id: str | None = None
    completed_encounters: set[str] = field(default_factory=set)
    pending_treasure: list[Item] | None = None