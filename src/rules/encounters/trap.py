"""Trap encounters and damage effects.

Saving-throw damage also applies when another subtype authors it. The
`damage` choice effect is parsed but cannot run yet.
"""

from model.encounter import Damage, Encounter, SavingThrowDamage
from model.game_session import GameSession
from rules.encounters import shared
from rules import dice
from rules.dice import RollDie


SUBTYPE = "trap"
EFFECTS = (Damage,)
SUPPORTED_EFFECTS = ()


def enter(session: GameSession, encounter: Encounter, roll_die: RollDie | None) -> None:
    """Spring the trap when the party enters."""
    if encounter.saving_throw_damage is not None:
        apply_saving_throw_damage(session, encounter.saving_throw_damage, roll_die)


def resolve(
    session: GameSession, encounter: Encounter, choice: object, roll_die: RollDie | None
) -> bool:
    """Resolve the player's choice for a trap encounter."""
    return shared.resolve(session, encounter, choice, roll_die)


def apply_saving_throw_damage(
    session: GameSession, effect: SavingThrowDamage, roll_die: RollDie | None
):
    """Each party member saves to avoid the configured damage."""
    results = []

    for member in session.party.members:
        target = member.saving_throws.get(effect.saving_throw.value)
        if target is None:
            target = 20
        save = dice.roll_save(target, roll_die)
        roll, saved = save.value, save.success
        damage = (
            0
            if saved
            else dice.roll(effect.count, effect.sides, effect.modifier, roll_die)
        )
        result = (
            "saves and avoids damage" if saved else f"fails and takes {damage} damage"
        )
        name = member.name or "Unnamed"
        save_name = effect.saving_throw.value.replace("_", "/")
        results.append(
            (member, damage, f"{name}: {save_name} save {roll} vs {target}; {result}.")
        )
    for member, damage, _ in results:
        member.damage_taken += damage
    session.encounter_report = "\n".join(report for _, _, report in results)
