"""Load and validate authored encounter and treasure-table definitions."""

import json
import math
from pathlib import Path

from model.encounter import (
    ENCOUNTER_SUBTYPES,
    Choice,
    Combat,
    Damage,
    DiceRoll,
    DramaRollSpec,
    Encounter,
    ItemReward,
    OpenShop,
    OpenTreasure,
    Recruit,
    RollOutcome,
    SavingThrowDamage,
    SetFlag,
    Teleport,
    TreasureEntry,
)
from model.item import Item, ItemType
from model.saving_throw import SavingThrow
from model.shop import ShopDefinition
from rules.dice import DIE_SIDES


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
    if die not in DIE_SIDES:
        raise ValueError(f"unknown drama die: {die}")
    target_value = raw["target"]
    if isinstance(target_value, bool) or not isinstance(target_value, (int, float)):
        raise ValueError("drama target must be a finite number")
    try:
        target = float(target_value)
    except OverflowError as exc:
        raise ValueError("drama target must be a finite number") from exc
    if not math.isfinite(target) or not 1 <= target <= DIE_SIDES[die]:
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
        if subtype not in ENCOUNTER_SUBTYPES:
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
