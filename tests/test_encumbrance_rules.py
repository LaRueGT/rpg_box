import csv
from pathlib import Path

import pytest

from model.character import Character
from model.item import Item
from rules.encumbrance_rules import (
    InventoryItem,
    item_weight,
    movement_rate,
    movement_rate_for_inventory,
    total_encumbrance,
)


@pytest.mark.parametrize(
    ("weight", "expected"),
    [(400, 120), (401, 90), (600, 90), (601, 60), (800, 60), (801, 30), (1600, 30), (1601, 0)],
)
def test_movement_rate_uses_inclusive_encumbrance_bands(weight, expected):
    assert movement_rate(weight) == expected


def test_movement_table_has_separate_turn_and_encounter_speeds():
    path = Path(__file__).parents[1] / "data" / "tables" / "movement_table.csv"
    with path.open(newline="") as table:
        rows = list(csv.DictReader(table))
    assert [(int(row["Turn Speed (ft/turn)"]), int(row["Encounter Speed (ft/round)"]))
            for row in rows] == [(120, 40), (90, 30), (60, 20), (30, 10)]


def test_table_items_and_miscellaneous_items_have_expected_weights():
    inventory = [InventoryItem("Plate mail"), InventoryItem("Sword"), "bedroll"]
    assert total_encumbrance(inventory) == 500 + 60 + 80


def test_quantity_and_unknown_items_are_counted():
    assert item_weight("gem") == 1
    assert total_encumbrance([InventoryItem("torch", quantity=3)]) == 80
    assert movement_rate_for_inventory([InventoryItem("Plate mail"), "bedroll"]) == 90


def test_miscellaneous_items_share_one_80_coin_allowance():
    assert total_encumbrance(["chain", "lock", "bell"]) == 80
    assert total_encumbrance(["sword", "chain", "lock", "bell"]) == 140
    assert total_encumbrance(["sword"]) == 60


def test_character_has_minimal_inventory_and_encumbrance_properties():
    character = Character()
    character.add_item("chainmail")
    character.add_item("rations", quantity=2)
    assert character.encumbrance == 480
    assert character.movement_rate == 90


def test_invalid_encumbrance_is_rejected():
    with pytest.raises(ValueError):
        movement_rate(-1)


@pytest.mark.parametrize("strength", [0, 1, 10, 18, 200])
def test_all_characters_have_same_capacity(strength):
    character = Character()
    character.strength = strength
    assert character.carrying_capacity == 1600


def test_modern_and_legacy_items_share_table_and_miscellaneous_rules():
    character = Character()
    character.inventory.add("gem")
    character.add_item("gem", quantity=2)
    character.inventory.add(Item("torch", quantity=1000))
    character.add_item("rations", quantity=1000)
    assert character.encumbrance == 83
    assert total_encumbrance([Item("sword"), InventoryItem("sword")]) == 120


def test_explicit_weights_are_per_item_even_for_miscellaneous_items():
    assert total_encumbrance([Item("torch", weight=80, quantity=2), "rations"]) == 240
    assert total_encumbrance([Item("gem", weight=0, quantity=3)]) == 0


def test_capacity_boundary_with_miscellaneous_allowance():
    character = Character()
    character.strength = 3
    character.inventory.add(Item("coin", quantity=1520))
    character.inventory.add(Item("torch", quantity=1000))
    character.inventory.add(Item("rations"))
    assert character.encumbrance == 1600
    with pytest.raises(ValueError):
        character.inventory.add(Item("gem"))
    assert character.encumbrance == 1600


@pytest.mark.parametrize("filename", ["armor_table.csv", "weapons_table.csv", "treasure_table.csv"])
def test_weight_lookup_matches_authored_tables(filename):
    with (Path(__file__).parents[1] / "data" / "tables" / filename).open(newline="") as table:
        for row in csv.reader(table):
            if row and row[-1].isdigit():
                assert item_weight(row[0]) == int(row[-1])


def test_container_capacity_uses_shared_miscellaneous_allowance():
    character = Character()
    bag = Item("bag", weight=0, container_capacity=81)
    character.inventory.add(bag)
    character.inventory.add(Item("torch", quantity=1000), container=bag)
    character.inventory.add(InventoryItem("rations"), container=bag)
    character.inventory.add(Item("gem"), container=bag)
    assert character.inventory.container_weight(bag) == 81
    with pytest.raises(ValueError):
        character.inventory.add(Item("gem"), container=bag)
