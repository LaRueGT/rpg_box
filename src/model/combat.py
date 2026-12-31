"""Active combat encounter state owned by the game session."""

from dataclasses import dataclass, field


@dataclass
class CombatantState:
    """One character or NPC taking part in the current fight."""

    id: str
    name: str
    side: str
    square: tuple[int, int]
    model: str
    initiative_rolls: tuple[int, ...] = ()


@dataclass
class CombatState:
    """Round, initiative, and turn order for the fight currently in progress."""

    round_number: int
    combatants: tuple[CombatantState, ...]
    turn_order: tuple[str, ...]
    turn_index: int = 0
    party_squares: tuple[tuple[int, int], ...] = ()
    opponent_square: tuple[int, int] | None = None
    log: tuple[str, ...] = field(default_factory=tuple)

    @property
    def active_combatant_id(self) -> str | None:
        if not self.turn_order:
            return None
        return self.turn_order[self.turn_index]

    def combatant(self, combatant_id: str) -> CombatantState:
        for combatant in self.combatants:
            if combatant.id == combatant_id:
                return combatant
        raise KeyError(combatant_id)
