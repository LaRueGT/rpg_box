"""Encounter definitions and per-session trigger and resolution rules."""

from dataclasses import dataclass
from random import random
from typing import Callable

from model.game_session import GameSession


@dataclass(frozen=True)
class Encounter:
    id: str
    name: str
    art: str
    text: str
    once: bool = False
    chance: float = 1.0

    def __post_init__(self):
        if not 0 <= self.chance <= 1:
            raise ValueError("Encounter chance must be between 0 and 1")

    def scene(self):
        return {
            "pages": [{"art": self.art, "text": self.text}],
            "choices": [{"label": "resolve", "value": "resolve"}],
            "show_choices_immediately": True,
        }


ENCOUNTERS = {
    "test_guard": Encounter(
        id="test_guard", name="Test guard", art="assets/characters/chainmail_guard.png",
        text="test encounter!", once=True,
    ),
}


def enter_encounter(session: GameSession, encounter_id: str | None,
                    roll: Callable[[], float] | None = None) -> Encounter | None:
    """Try a cell's encounter on entry; unknown IDs are reserved content."""
    encounter = ENCOUNTERS.get(encounter_id)
    if encounter is None or session.active_encounter_id is not None:
        return None
    if encounter.once and encounter.id in session.completed_encounters:
        return None
    if encounter.chance < 1 and (roll or random)() >= encounter.chance:
        return None
    session.active_encounter_id = encounter.id
    return encounter


def resolve_encounter(session: GameSession, choice: object) -> bool:
    if choice != "resolve" or session.active_encounter_id not in ENCOUNTERS:
        return False
    session.completed_encounters.add(session.active_encounter_id)
    session.active_encounter_id = None
    return True