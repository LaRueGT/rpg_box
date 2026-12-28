"""Encounter definitions and per-session trigger and resolution rules."""

from dataclasses import dataclass
import json
import math
from pathlib import Path
from random import randint, random
from typing import Callable

from model.game_session import GameSession
from model.item import Item, ItemType
from rules.combat_rules import SavingThrow
from rules.commerce import ShopDefinition, ShopState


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

    def scene(self):
        return {
            "pages": [{"art": self.art, "text": self.text}],
            "choices": [
                {"label": choice.label, "value": choice.value}
                for choice in self.choices
            ],
            "show_choices_immediately": True,
        }


ENCOUNTER_DATA_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "encounters" / "encounters.json"
)


def _object(value, field, allowed, required=()):
    if not isinstance(value, dict):
        raise ValueError(f"{field} must be an object")
    unknown, missing = value.keys() - set(allowed), set(required) - value.keys()
    if unknown or missing:
        raise ValueError(
            f"{field}: unknown fields {sorted(unknown)}, missing fields {sorted(missing)}"
        )
    return value


def _string(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value


def _int(value, field):
    if type(value) is not int:
        raise ValueError(f"{field} must be an integer")
    return value


def _drama_roll_definition(raw):
    _object(
        raw,
        "drama_roll",
        ("die", "target", "comparison", "reveal_target"),
        ("die", "target", "comparison", "reveal_target"),
    )
    die = _string(raw["die"], "drama die")
    if die not in DRAMA_DIE_SIDES:
        raise ValueError(f"unknown drama die: {die}")
    target_value = raw["target"]
    if isinstance(target_value, bool) or not isinstance(target_value, (int, float)):
        raise ValueError("drama target must be a finite number")
    try:
        target = float(target_value)
    except OverflowError as exc:
        raise ValueError("drama target must be a finite number") from exc
    if not math.isfinite(target) or not 1 <= target <= DRAMA_DIE_SIDES[die]:
        raise ValueError("drama target must be within the die range")
    comparison = _string(raw["comparison"], "drama comparison")
    if comparison not in ("above", "below"):
        raise ValueError("drama comparison must be above or below")
    reveal_target = raw["reveal_target"]
    if type(reveal_target) is not bool:
        raise ValueError("reveal_target must be boolean")
    return DramaRollSpec(die, target, comparison, reveal_target)


def _list(value, field):
    if not isinstance(value, list):
        raise ValueError(f"{field} must be a list")
    return value


def _effect(raw):
    if not isinstance(raw, dict):
        raise ValueError("effect must be an object")
    kind = raw.get("type")
    specs = {
        "teleport": (Teleport, ("area_id", "position")),
        "set_flag": (SetFlag, ("name",)),
        "damage": (Damage, ("target", "amount")),
        "item_reward": (ItemReward, ("item_id", "target")),
        "recruit": (Recruit, ("character_id",)),
        "combat": (Combat, ("combat_id",)),
        "open_treasure": (OpenTreasure, ("table_id",)),
        "open_shop": (OpenShop, ()),
    }
    if not isinstance(kind, str) or kind not in specs:
        raise ValueError(f"unknown effect type: {kind}")
    cls, required = specs[kind]
    optional = {
        "teleport": ("facing",),
        "set_flag": ("value",),
        "item_reward": ("quantity",),
    }.get(kind, ())
    _object(raw, "effect", ("type", *required, *optional), ("type", *required))
    values = {key: raw[key] for key in (*required, *optional) if key in raw}
    for key, value in values.items():
        if key == "position":
            if not isinstance(value, list) or len(value) != 2:
                raise ValueError("position must contain two integers")
            values[key] = tuple(_int(v, "position") for v in value)
        elif key == "value":
            if type(value) is not bool:
                raise ValueError("flag value must be boolean")
        elif key in ("amount", "quantity"):
            if _int(value, key) < 1:
                raise ValueError(f"{key} must be positive")
        else:
            _string(value, key)
    return cls(**values)


def _effects(raw):
    return tuple(_effect(item) for item in _list(raw, "effects"))


def _dice_fields(raw):
    sides = _int(raw.get("sides"), "sides")
    count = _int(raw.get("count", 1), "count")
    modifier = _int(raw.get("modifier", 0), "modifier")
    if sides < 2 or count < 1:
        raise ValueError("Dice need at least two sides and one die")
    return sides, count, modifier


def _choice(raw):
    _object(raw, "choice", ("label", "value", "effects", "roll"), ("label", "value"))
    roll = None
    if "roll" in raw:
        data = _object(
            raw["roll"],
            "roll",
            ("sides", "count", "modifier", "outcomes"),
            ("sides", "outcomes"),
        )
        sides, count, modifier = _dice_fields(data)
        outcomes = []
        for outcome in _list(data["outcomes"], "outcomes"):
            _object(
                outcome,
                "outcome",
                ("minimum", "maximum", "effects"),
                ("minimum", "maximum"),
            )
            outcomes.append(
                RollOutcome(
                    _int(outcome["minimum"], "minimum"),
                    _int(outcome["maximum"], "maximum"),
                    _effects(outcome.get("effects", [])),
                )
            )
        roll = DiceRoll(sides, tuple(outcomes), count, modifier)
    return Choice(
        _string(raw["label"], "label"),
        _string(raw["value"], "value"),
        _effects(raw.get("effects", [])),
        roll,
    )


def _item_definition(raw):
    fields = (
        "name",
        "weight",
        "gold_value",
        "item_type",
        "stat_modifiers",
        "quantity",
        "two_handed",
        "container_capacity",
        "container_size",
        "magical",
        "identified",
    )
    _object(raw, "item", fields, ("name",))
    _string(raw["name"], "item name")
    for key in ("weight", "gold_value", "container_capacity"):
        value = raw.get(key)
        if key == "gold_value" and key in raw and value is None:
            raise ValueError("item gold_value must be a non-negative number")
        if value is not None and (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value < 0
        ):
            raise ValueError(f"item {key} must be a non-negative number")
    if "quantity" in raw and _int(raw["quantity"], "quantity") < 1:
        raise ValueError("item quantity must be positive")
    if "two_handed" in raw and type(raw["two_handed"]) is not bool:
        raise ValueError("two_handed must be boolean")
    for key in ("magical", "identified"):
        if key in raw and type(raw[key]) is not bool:
            raise ValueError(f"{key} must be boolean")
    if "item_type" in raw:
        try:
            ItemType(_string(raw["item_type"], "item_type").upper())
        except ValueError as exc:
            raise ValueError("invalid item type") from exc
    if "stat_modifiers" in raw:
        if not isinstance(raw["stat_modifiers"], dict):
            raise ValueError("stat_modifiers must be an object")
        for key, value in raw["stat_modifiers"].items():
            _string(key, "stat modifier")
            _int(value, "stat modifier")
    if raw.get("container_size") not in (None, "small", "large"):
        raise ValueError("invalid container size")
    return dict(raw)


def _shop_definition(raw):
    _object(raw, "shop", ("stock", "funds", "buys", "appraisal_fee"))
    stock = tuple(
        Item(**_item_definition(item)) for item in _list(raw.get("stock", []), "stock")
    )
    for item in stock:
        if type(item.gold_value) is not int:
            raise ValueError("shop prices must be integers")
    funds, fee = raw.get("funds"), raw.get("appraisal_fee")
    for key, value in (("funds", funds), ("appraisal_fee", fee)):
        if value is not None and _int(value, key) < 0:
            raise ValueError(f"{key} must be non-negative")
    buys = tuple(
        ItemType(_string(value, "buy type").upper())
        for value in _list(raw.get("buys", [item.value for item in ItemType]), "buys")
    )
    return ShopDefinition(stock, funds, buys, fee)


def load_encounters(path=ENCOUNTER_DATA_PATH):
    """Load and validate encounter and treasure definitions from JSON."""
    with open(path, encoding="utf-8") as source:
        data = json.load(source)
    _object(
        data,
        "encounter data",
        ("encounters", "treasure_tables"),
        ("encounters", "treasure_tables"),
    )
    tables = {}
    for table in _list(data["treasure_tables"], "treasure_tables"):
        _object(table, "treasure table", ("id", "entries"), ("id", "entries"))
        table_id = _string(table["id"], "table id")
        if table_id in tables:
            raise ValueError(f"duplicate treasure table: {table_id}")
        entries = []
        for entry in _list(table["entries"], "entries"):
            _object(
                entry,
                "treasure entry",
                ("item", "sides", "count", "modifier", "minimum", "maximum"),
                ("item", "sides", "minimum", "maximum"),
            )
            sides, count, modifier = _dice_fields(entry)
            minimum, maximum = (
                _int(entry["minimum"], "minimum"),
                _int(entry["maximum"], "maximum"),
            )
            if not count + modifier <= minimum <= maximum <= count * sides + modifier:
                raise ValueError("treasure range outside dice totals")
            entries.append(
                TreasureEntry(
                    _item_definition(entry["item"]),
                    sides,
                    minimum,
                    maximum,
                    count,
                    modifier,
                )
            )
        tables[table_id] = tuple(entries)
    definitions = {}
    for raw in _list(data["encounters"], "encounters"):
        _object(
            raw,
            "encounter",
            (
                "id",
                "name",
                "art",
                "text",
                "once",
                "chance",
                "choices",
                "subtype",
                "saving_throw_damage",
                "shop",
                "drama_roll",
            ),
            ("id", "name", "art", "text"),
        )
        encounter_id = _string(raw["id"], "encounter id")
        if encounter_id in definitions:
            raise ValueError(f"duplicate encounter: {encounter_id}")
        subtype = raw.get("subtype", "generic")
        if subtype not in (
            "generic",
            "treasure",
            "character",
            "combat",
            "trap",
            "shop",
            "drama_roll",
        ):
            raise ValueError("unknown encounter subtype")
        shop = _shop_definition(raw["shop"]) if "shop" in raw else None
        if (subtype == "shop") != (shop is not None):
            raise ValueError("shop encounters require a shop definition")
        drama_roll = (
            _drama_roll_definition(raw["drama_roll"]) if "drama_roll" in raw else None
        )
        if (subtype == "drama_roll") != (drama_roll is not None):
            raise ValueError("drama_roll encounters require a drama roll definition")
        once, chance = raw.get("once", False), raw.get("chance", 1.0)
        if (
            type(once) is not bool
            or isinstance(chance, bool)
            or not isinstance(chance, (int, float))
            or not math.isfinite(chance)
            or not 0 <= chance <= 1
        ):
            raise ValueError("invalid encounter once or chance")
        choices = tuple(
            _choice(choice)
            for choice in _list(
                raw.get("choices", [{"label": "resolve", "value": "resolve"}]),
                "choices",
            )
        )
        save_damage = None
        if "saving_throw_damage" in raw:
            data = _object(
                raw["saving_throw_damage"],
                "saving_throw_damage",
                ("saving_throw", "sides", "count", "modifier"),
                ("saving_throw", "sides"),
            )
            sides, count, modifier = _dice_fields(data)
            if count + modifier < 0:
                raise ValueError("damage cannot be negative")
            save_damage = SavingThrowDamage(
                SavingThrow(data["saving_throw"]), sides, count, modifier
            )
        definition = Encounter(
            encounter_id,
            _string(raw["name"], "name"),
            _string(raw["art"], "art"),
            _string(raw["text"], "text"),
            once,
            chance,
            choices,
            subtype,
            save_damage,
            shop,
            drama_roll,
        )
        for choice in choices:
            outcomes = choice.roll.outcomes if choice.roll else ()
            for effect in (
                *choice.effects,
                *(effect for outcome in outcomes for effect in outcome.effects),
            ):
                if isinstance(effect, OpenTreasure) and effect.table_id not in tables:
                    raise ValueError(f"unknown treasure table: {effect.table_id}")
                if isinstance(effect, OpenShop) and shop is None:
                    raise ValueError("open_shop requires a shop definition")
        definitions[encounter_id] = definition
    return definitions, tables


ENCOUNTERS, TREASURE_TABLES = load_encounters()


def roll_treasure(
    table_id: str, roll_die: Callable[[int, int], int] = randint
) -> list[Item]:
    """Evaluate a table without changing session state; each entry rolls independently."""
    items = []
    for entry in TREASURE_TABLES[table_id]:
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


def enter_encounter(
    session: GameSession,
    encounter_id: str | None,
    roll: Callable[[], float] | None = None,
    *,
    allow_completed: bool = False,
    roll_die: Callable[[int, int], int] | None = None,
) -> Encounter | None:
    """Try a cell's encounter on entry; unknown IDs are reserved content."""
    encounter = ENCOUNTERS.get(encounter_id)
    if encounter is None or session.active_encounter_id is not None:
        return None
    if (
        encounter.once
        and encounter.id in session.completed_encounters
        and not allow_completed
    ):
        return None
    if encounter.chance < 1 and (roll or random)() >= encounter.chance:
        return None
    session.encounter_report = ""
    session.drama_roll_result = None
    if encounter.saving_throw_damage is not None:
        _saving_throw_damage(
            session, encounter.saving_throw_damage, roll_die or randint
        )
    session.active_encounter_id = encounter.id
    return encounter


def roll_drama_encounter(
    session: GameSession,
    encounter_id: str,
    roll_die: Callable[[int, int], int] = randint,
) -> DramaRollResult:
    """Roll an active drama encounter once and retain its result in the session."""
    encounter = ENCOUNTERS.get(encounter_id)
    if (
        session.active_encounter_id != encounter_id
        or encounter is None
        or encounter.drama_roll is None
    ):
        raise ValueError("drama encounter is not active")
    if session.drama_roll_result is not None:
        if not isinstance(session.drama_roll_result, DramaRollResult):
            raise ValueError("invalid saved drama roll result")
        return session.drama_roll_result

    def die(sides):
        value = roll_die(1, sides)
        if type(value) is not int or not 1 <= value <= sides:
            raise ValueError("Die result outside its range")
        return value

    spec = encounter.drama_roll
    maximum = DRAMA_DIE_SIDES[spec.die]
    if spec.die == "percentile":
        tens_roll, ones_roll = die(10), die(10)
        tens = (tens_roll - 1) * 10
        ones = ones_roll % 10
        value = tens + ones or 100
        ones_text = "10 (0)" if ones_roll == 10 else str(ones_roll)
        roll_text = f"{tens:02} + {ones_text} = {value}"
    else:
        value = die(maximum)
        roll_text = (
            ("Heads" if value == 1 else "Tails")
            if spec.die == "coinflip"
            else str(value)
        )
    success = value > spec.target if spec.comparison == "above" else value < spec.target
    result = DramaRollResult(
        spec.die,
        value,
        maximum,
        spec.target,
        spec.comparison,
        spec.reveal_target,
        success,
        roll_text,
    )
    session.drama_roll_result = result
    return result


def complete_drama_encounter(session: GameSession, encounter_id: str) -> bool:
    """Finish a drama encounter after its retained result has been shown."""
    encounter = ENCOUNTERS.get(encounter_id)
    result = session.drama_roll_result
    if (
        session.active_encounter_id != encounter_id
        or encounter is None
        or encounter.drama_roll is None
        or not isinstance(result, DramaRollResult)
    ):
        return False
    outcome = "Success" if result.success else "Failure"
    session.encounter_report = f"{result.roll_text}. {outcome}."
    session.completed_encounters.add(encounter_id)
    session.active_encounter_id = None
    session.drama_roll_result = None
    return True


def _saving_throw_damage(
    session: GameSession, effect: SavingThrowDamage, roll_die: Callable[[int, int], int]
):
    """Each party member saves to avoid the configured damage."""
    results = []

    def die(sides):
        value = roll_die(1, sides)
        if type(value) is not int or not 1 <= value <= sides:
            raise ValueError("Die result outside its range")
        return value

    for member in session.party.members:
        target = member.saving_throws.get(effect.saving_throw.value)
        if target is None:
            target = 20
        roll = die(20)
        saved = roll >= target
        damage = (
            0
            if saved
            else sum(die(effect.sides) for _ in range(effect.count)) + effect.modifier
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


def choice_effects(
    choice: Choice, roll_die: Callable[[int, int], int] = randint
) -> tuple[Effect, ...]:
    """Evaluate one choice, returning authored effects without applying them."""
    if choice.roll is None:
        return choice.effects
    roll = choice.roll
    dice = [roll_die(1, roll.sides) for _ in range(roll.count)]
    if any(
        not isinstance(value, int) or not 1 <= value <= roll.sides for value in dice
    ):
        raise ValueError("Die result outside its range")
    total = sum(dice) + roll.modifier
    outcome = next(
        outcome
        for outcome in roll.outcomes
        if outcome.minimum <= total <= outcome.maximum
    )
    return choice.effects + outcome.effects


def resolve_encounter(
    session: GameSession, choice: object, roll_die: Callable[[int, int], int] = randint
) -> bool:
    encounter = ENCOUNTERS.get(session.active_encounter_id)
    if encounter is None or encounter.drama_roll is not None:
        return False
    selected = next((item for item in encounter.choices if item.value == choice), None)
    if selected is None:
        return False
    effects = choice_effects(selected, roll_die)
    if any(
        not isinstance(effect, (Teleport, SetFlag, OpenTreasure, OpenShop))
        for effect in effects
    ):
        raise NotImplementedError(
            "Encounter outcome requires an unimplemented effect handler"
        )
    shop_effects = [effect for effect in effects if isinstance(effect, OpenShop)]
    if shop_effects and (session.pending_shop is not None or encounter.shop is None):
        raise ValueError("Cannot open shop")
    treasure_effects = [
        effect for effect in effects if isinstance(effect, OpenTreasure)
    ]
    if treasure_effects and session.pending_treasure is not None:
        raise ValueError("Pending treasure must be distributed before opening more")
    if (
        treasure_effects
        and encounter.once
        and encounter.id in session.treasure_contents
    ):
        treasure = session.treasure_contents[encounter.id]
    else:
        treasure = [
            item
            for effect in treasure_effects
            for item in roll_treasure(effect.table_id, roll_die)
        ]
    for effect in effects:
        if isinstance(effect, Teleport):
            session.area_id, session.position = effect.area_id, effect.position
            if effect.facing is not None:
                session.facing = effect.facing
        elif isinstance(effect, SetFlag):
            session.event_flags[effect.name] = effect.value
    if treasure_effects:
        session.pending_treasure = treasure
        if encounter.once:
            session.treasure_contents[encounter.id] = treasure
    if shop_effects:
        if encounter.id not in session.shop_states:
            session.shop_states[encounter.id] = ShopState.create(encounter.shop)
        session.pending_shop = encounter.id
    session.completed_encounters.add(encounter.id)
    session.active_encounter_id = None
    return True
