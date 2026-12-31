"""Presentation-neutral encounter definitions and drama-roll results.

`rules.encounter_data` builds these from JSON; `rules.encounter_rules` and the
modules in `rules.encounters` apply them to a `GameSession`.
"""

from dataclasses import dataclass

from model.saving_throw import SavingThrow
from model.shop import ShopDefinition


ENCOUNTER_SUBTYPES = (
    "generic",
    "treasure",
    "character",
    "combat",
    "trap",
    "shop",
    "drama_roll",
)


@dataclass(frozen=True)
class Teleport:
    area_id: str
    position: tuple[int, int]
    facing: str | None = None

    def __post_init__(self):
        if self.facing is not None and self.facing not in (
            "north",
            "east",
            "south",
            "west",
        ):
            raise ValueError("invalid facing")


@dataclass(frozen=True)
class SetFlag:
    name: str
    value: bool = True


@dataclass(frozen=True)
class Damage:
    target: str
    amount: int


@dataclass(frozen=True)
class ItemReward:
    item_id: str
    target: str
    quantity: int = 1


@dataclass(frozen=True)
class Recruit:
    character_id: str


@dataclass(frozen=True)
class Combat:
    # Authored combat effects are parsed, but await a session-owned combat lifecycle.
    combat_id: str


@dataclass(frozen=True)
class OpenTreasure:
    table_id: str


@dataclass(frozen=True)
class OpenShop:
    pass


@dataclass(frozen=True)
class TreasureEntry:
    item: dict
    sides: int
    minimum: int
    maximum: int
    count: int = 1
    modifier: int = 0


Effect = (
    Teleport
    | SetFlag
    | Damage
    | ItemReward
    | Recruit
    | Combat
    | OpenTreasure
    | OpenShop
)


@dataclass(frozen=True)
class RollOutcome:
    minimum: int
    maximum: int
    effects: tuple[Effect, ...] = ()


@dataclass(frozen=True)
class DiceRoll:
    sides: int
    outcomes: tuple[RollOutcome, ...]
    count: int = 1
    modifier: int = 0

    def __post_init__(self):
        if self.sides < 2 or self.count < 1:
            raise ValueError("Dice need at least two sides and one die")
        low, high = self.count + self.modifier, self.count * self.sides + self.modifier
        expected = low
        for outcome in sorted(self.outcomes, key=lambda outcome: outcome.minimum):
            if outcome.minimum != expected or outcome.maximum < outcome.minimum:
                raise ValueError("Roll outcomes must cover the range exactly once")
            expected = outcome.maximum + 1
        if expected != high + 1:
            raise ValueError("Roll outcomes must cover the range exactly once")


@dataclass(frozen=True)
class Choice:
    label: str
    value: str
    effects: tuple[Effect, ...] = ()
    roll: DiceRoll | None = None


@dataclass(frozen=True)
class SavingThrowDamage:
    saving_throw: SavingThrow
    sides: int
    count: int = 1
    modifier: int = 0


DRAMA_DIE_SIDES = {
    "coinflip": 2,
    "d4": 4,
    "d6": 6,
    "d8": 8,
    "d10": 10,
    "d12": 12,
    "d20": 20,
    "percentile": 100,
}


@dataclass(frozen=True)
class DramaRollSpec:
    die: str
    target: float
    comparison: str
    reveal_target: bool


@dataclass(frozen=True)
class DramaRollResult:
    die: str
    value: int
    maximum: int
    target: float
    comparison: str
    reveal_target: bool
    success: bool
    roll_text: str


@dataclass(frozen=True)
class Encounter:
    id: str
    name: str
    art: str
    text: str
    once: bool = False
    chance: float = 1.0
    choices: tuple[Choice, ...] = (Choice("resolve", "resolve"),)
    subtype: str = "generic"
    saving_throw_damage: SavingThrowDamage | None = None
    shop: ShopDefinition | None = None
    drama_roll: DramaRollSpec | None = None

    def __post_init__(self):
        if not 0 <= self.chance <= 1:
            raise ValueError("Encounter chance must be between 0 and 1")
        values = [choice.value for choice in self.choices]
        if not values or len(set(values)) != len(values):
            raise ValueError("Encounter choices must have unique values")
        if (self.subtype == "drama_roll") != (self.drama_roll is not None):
            raise ValueError("drama_roll encounters require a drama roll definition")

    def scene(self) -> dict[str, object]:
        """Return the scene mapping shown by the matte and exploration pages.

        Keys are `pages` (a list of `art`/`text` mappings), `choices` (a list
        of `label`/`value` mappings), and `show_choices_immediately`.
        """
        return {
            "pages": [{"art": self.art, "text": self.text}],
            "choices": [
                {"label": choice.label, "value": choice.value}
                for choice in self.choices
            ],
            "show_choices_immediately": True,
        }
