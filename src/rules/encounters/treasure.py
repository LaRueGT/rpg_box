"""Treasure encounters, treasure-table rolls, and reward effects.

The `item_reward` effect is parsed but cannot run yet.
"""

from random import randint

from model.encounter import Encounter, ItemReward, OpenTreasure
from model.game_session import GameSession
from model.item import Item
from rules import encounter_data
from rules.encounters import shared
from rules.encounters.shared import ApplyEffects, RollDie


SUBTYPE = "treasure"
EFFECTS = (OpenTreasure, ItemReward)
SUPPORTED_EFFECTS = (OpenTreasure,)


def enter(session: GameSession, encounter: Encounter, roll_die: RollDie) -> None:
    """Run when a treasure encounter is triggered."""
    shared.enter(session, encounter, roll_die)


def resolve(
    session: GameSession, encounter: Encounter, choice: object, roll_die: RollDie
) -> bool:
    """Resolve the player's choice for a treasure encounter."""
    return shared.resolve(session, encounter, choice, roll_die)


def roll_treasure(table_id: str, roll_die: RollDie = randint) -> list[Item]:
    """Evaluate a table without changing session state; each entry rolls independently."""
    items = []
    for entry in encounter_data.TREASURE_TABLES[table_id]:
        dice = [roll_die(1, entry.sides) for _ in range(entry.count)]
        if any(
            type(value) is not int or not 1 <= value <= entry.sides for value in dice
        ):
            raise ValueError("Die result outside its range")
        if entry.minimum <= sum(dice) + entry.modifier <= entry.maximum:
            definition = dict(entry.item)
            if "stat_modifiers" in definition:
                definition["stat_modifiers"] = dict(definition["stat_modifiers"])
            items.append(Item(**definition))
    return items


def prepare_effects(
    session: GameSession, encounter: Encounter, effects: tuple, roll_die: RollDie
) -> ApplyEffects:
    """Roll treasure once per one-time encounter and queue it for distribution."""
    if session.pending_treasure is not None:
        raise ValueError("Pending treasure must be distributed before opening more")
    if encounter.once and encounter.id in session.treasure_contents:
        treasure = session.treasure_contents[encounter.id]
    else:
        treasure = [
            item
            for effect in effects
            for item in roll_treasure(effect.table_id, roll_die)
        ]

    def apply():
        session.pending_treasure = treasure
        if encounter.once:
            session.treasure_contents[encounter.id] = treasure

    return apply
