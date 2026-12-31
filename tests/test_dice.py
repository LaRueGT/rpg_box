"""Shared dice mechanics and the rule that only `rules.dice` owns gameplay randomness."""

import ast
from pathlib import Path

import pytest

from model.character import Character
from model.encounter import RollOutcome
from model.pcclass import PCClass
from rules import character_creation, combat_rules, dice, leveling_rules
from ui import variants


SRC = Path(__file__).resolve().parents[1] / "src"


def scripted(*values):
    remaining = iter(values)
    return lambda low, high: next(remaining)


def no_roll(*args):
    raise AssertionError("no roll expected")


def _imported_modules(path):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            yield node.module
            yield from (f"{node.module}.{alias.name}" for alias in node.names)


def test_only_dice_rules_import_a_random_source():
    offenders = []
    for path in SRC.rglob("*.py"):
        relative = path.relative_to(SRC).as_posix()
        if relative.startswith("tools/") or relative in ("rules/dice.py", "ui/variants.py"):
            continue
        for module in _imported_modules(path):
            if module.split(".")[0] in ("random", "secrets") or module.startswith(
                "numpy.random"
            ):
                offenders.append(relative)
    assert offenders == []


def test_rolls_sum_dice_and_modifier():
    assert dice.roll(3, 6, 2, scripted(1, 2, 6)) == 11
    assert dice.roll_each(2, 4, scripted(4, 3)) == (4, 3)
    assert 3 <= dice.roll(3, 6) <= 18


@pytest.mark.parametrize("value", [0, 7, True, 2.0, "3"])
def test_impossible_results_are_rejected(value):
    with pytest.raises(ValueError, match="outside its range"):
        dice.roll_one(6, scripted(value))


def test_invalid_dice_are_rejected():
    with pytest.raises(ValueError):
        dice.roll_one(0, no_roll)
    with pytest.raises(ValueError):
        dice.roll(-1, 6, roll_die=no_roll)
    with pytest.raises(ValueError):
        dice.roll_between(5, 4, no_roll)
    with pytest.raises(ValueError):
        dice.choose((), no_roll)


def test_default_roller_is_read_at_call_time(monkeypatch):
    monkeypatch.setattr(dice, "default_roll_die", scripted(5))
    assert dice.roll(1, 6) == 5


def test_reroll_happens_only_once():
    assert dice.roll_with_reroll(8, (1,), scripted(1, 1)) == 1
    assert dice.roll_with_reroll(8, (1,), scripted(3)) == 3


def test_ranges_and_choices():
    assert dice.roll_between(5, 10, scripted(1)) == 5
    assert dice.roll_between(5, 10, scripted(6)) == 10
    assert dice.choose(("a", "b", "c"), scripted(2)) == "b"


def test_chance_checks():
    assert dice.check_chance(1, no_roll)
    assert not dice.check_chance(0, no_roll)
    assert dice.check_chance(0.5, lambda: 0.49)
    assert not dice.check_chance(0.5, lambda: 0.5)


@pytest.mark.parametrize(
    ("comparison", "expected"),
    [
        ("above", (False, False, True)),
        ("below", (True, False, False)),
        ("at_least", (False, True, True)),
        ("at_most", (True, True, False)),
    ],
)
def test_comparisons(comparison, expected):
    assert tuple(dice.succeeds(v, 10, comparison) for v in (9, 10, 11)) == expected


def test_unknown_comparison_is_rejected():
    with pytest.raises(ValueError):
        dice.succeeds(1, 1, "equal")


def test_table_lookup():
    low, high = RollOutcome(1, 3), RollOutcome(4, 6)
    assert dice.find_outcome(3, (low, high)) is low
    assert dice.find_outcome(4, (low, high)) is high
    with pytest.raises(ValueError):
        dice.find_outcome(7, (low, high))


def test_every_percentile_pair_maps_to_a_distinct_result():
    results = set()
    for tens in range(1, 11):
        for ones in range(1, 11):
            result = dice.roll_percentile(scripted(tens, ones))
            assert dice.percentile_faces(result.value) == (
                result.tens,
                result.ones_face,
            )
            results.add(result.value)
    assert results == set(range(1, 101))


def test_coin_flip():
    assert dice.coin_side(dice.flip_coin(scripted(1))) == "heads"
    assert dice.coin_side(dice.flip_coin(scripted(2))) == "tails"


def test_variants_do_not_consume_gameplay_rolls(monkeypatch):
    monkeypatch.setattr(dice, "default_roll_die", no_roll)
    assert 1 <= variants.variant_number(5) <= 5
    assert variants.pick_variant(["a", "b"]) in ("a", "b")


def test_character_rules_accept_injected_rolls():
    assert set(character_creation.roll_base_stats(lambda low, high: 4).values()) == {12}

    hero = Character()
    hero.constitution = 10
    hero.char_classes = [PCClass.Fighter]
    leveling_rules.roll_hp_for_character(hero, scripted(1, 6))
    assert hero.max_hp == 6

    hero.saving_throws["breath"] = 12
    assert combat_rules.roll_saving_throw(hero, "breath", scripted(12))
    assert not combat_rules.roll_saving_throw(hero, "breath", scripted(11))
