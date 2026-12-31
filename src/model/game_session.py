"""Runtime state for a single adventure."""

from dataclasses import dataclass, field

from model.encounter import DramaRollResult
from model.party import Party
from model.item import Item
from model.shop import ShopState


@dataclass
class GameSession:
    """Keep the party's current adventure location and event flags together."""

    # Future active combat state belongs here so it survives page transitions.
    party: Party
    area_id: str = "dungeon_entrance"
    position: tuple[int, int] = (0, 0)
    facing: str = "north"
    event_flags: dict[str, bool] = field(default_factory=dict)
    active_encounter_id: str | None = None
    completed_encounters: set[str] = field(default_factory=set)
    pending_treasure: list[Item] | None = None
    elapsed_seconds: int = 0
    treasure_contents: dict[str, list[Item]] = field(default_factory=dict)
    encounter_report: str = ""
    drama_roll_result: DramaRollResult | None = None
    pending_shop: str | None = None
    shop_states: dict[str, ShopState] = field(default_factory=dict)
    camping: bool = False

    @property
    def time_display(self) -> str:
        seconds = (12 * 3600 + self.elapsed_seconds) % (24 * 3600)
        hour, remainder = divmod(seconds, 3600)
        minute = remainder // 60
        return f"{hour % 12 or 12}:{minute:02d} {'AM' if hour < 12 else 'PM'}"
