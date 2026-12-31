from dataclasses import replace
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from model.game_session import GameSession
from model.party import Party
from rules import encounter_data, encounter_rules
from rules.encounters import drama_roll
from ui.drama_roll_dialog import (
    FACE_COLUMNS,
    FACE_LABELS,
    DramaRollDialog,
    coin_face_name,
    face_uv_range,
    percentile_face_values,
)


DRAMA_IDS = {
    "test_coinflip",
    "test_d4",
    "test_d6",
    "test_d8",
    "test_d10",
    "test_d12",
    "test_d20",
    "test_percentile",
}


def _start(encounter_id):
    session = GameSession(Party())
    assert encounter_rules.enter_encounter(session, encounter_id) is not None
    return session


def test_dice_test_encounters_are_configured_in_data():
    definitions = {
        key for key, value in encounter_data.ENCOUNTERS.items() if value.drama_roll
    }
    assert definitions == DRAMA_IDS
    assert all(encounter_data.ENCOUNTERS[key].subtype == "drama_roll" for key in DRAMA_IDS)
    assert all(encounter_data.ENCOUNTERS[key].drama_roll.reveal_target for key in DRAMA_IDS)


def test_drama_dialog_hides_comparison_direction_with_a_concealed_target():
    spec = replace(
        encounter_data.ENCOUNTERS["test_d4"].drama_roll,
        comparison="below",
        reveal_target=False,
    )
    assert DramaRollDialog._target_text(spec) == "Target: Concealed"


def test_face_atlas_uvs_cover_every_numbered_face_once():
    for die, labels in FACE_LABELS.items():
        ranges = []
        rows = (len(labels) + FACE_COLUMNS - 1) // FACE_COLUMNS
        for index, label in enumerate(labels):
            value = int(label)
            column, row = index % FACE_COLUMNS, index // FACE_COLUMNS
            assert face_uv_range(die, value) == pytest.approx(
                (
                    column / FACE_COLUMNS,
                    (column + 1) / FACE_COLUMNS,
                    1 - (row + 1) / rows,
                    1 - row / rows,
                )
            )
            ranges.append(face_uv_range(die, value))
        assert len(set(ranges)) == len(labels)


@pytest.mark.parametrize(
    ("result", "expected"),
    [(1, (0, 1)), (10, (10, 10)), (47, (40, 7)), (50, (50, 10)), (100, (0, 10))],
)
def test_percentile_face_values_preserve_tens_ones_and_hundred(result, expected):
    assert percentile_face_values(result) == expected


@pytest.mark.parametrize("result", [0, 101])
def test_percentile_face_values_reject_out_of_range_results(result):
    with pytest.raises(ValueError, match="between 1 and 100"):
        percentile_face_values(result)


@pytest.mark.parametrize(("value", "expected"), [(1, "heads"), (2, "tails")])
def test_coin_result_selects_the_matching_side(value, expected):
    assert coin_face_name(value) == expected


@pytest.mark.parametrize("value", [0, 3])
def test_coin_result_rejects_out_of_range_values(value):
    with pytest.raises(ValueError, match="Coin results"):
        coin_face_name(value)


@pytest.mark.parametrize(
    ("die", "expected_sound", "unused_sound"),
    [
        ("coinflip", "play_coin_ting", "play_dice_roll"),
        ("d20", "play_dice_roll", "play_coin_ting"),
    ],
)
def test_drama_roll_plays_material_specific_sound(die, expected_sound, unused_sound):
    result = SimpleNamespace(die=die)
    ui = SimpleNamespace(play_coin_ting=Mock(), play_dice_roll=Mock())
    dialog = SimpleNamespace(
        _destroyed=False,
        result=None,
        roll_callback=Mock(return_value=result),
        show_result=Mock(),
        ui=ui,
    )

    DramaRollDialog.roll(dialog)

    getattr(ui, expected_sound).assert_called_once_with()
    getattr(ui, unused_sound).assert_not_called()


@pytest.mark.parametrize(
    ("encounter_id", "value", "expected_success"),
    [
        ("test_coinflip", 1, False),
        ("test_coinflip", 2, True),
        ("test_d4", 2, False),
        ("test_d4", 3, True),
        ("test_d6", 3, False),
        ("test_d6", 4, True),
        ("test_d12", 8, True),
        ("test_d20", 12, False),
        ("test_d20", 13, True),
    ],
)
def test_drama_roll_uses_strict_above_target(encounter_id, value, expected_success):
    session = _start(encounter_id)
    result = drama_roll.roll_drama_encounter(
        session, encounter_id, lambda low, high: value
    )
    assert result.value == value
    assert result.success is expected_success
    assert (
        drama_roll.roll_drama_encounter(
            session,
            encounter_id,
            lambda low, high: (_ for _ in ()).throw(AssertionError()),
        )
        == result
    )


def test_drama_roll_below_comparison_and_hidden_target(monkeypatch):
    original = encounter_data.ENCOUNTERS["test_d4"]
    spec = replace(
        original.drama_roll, comparison="below", target=3, reveal_target=False
    )
    monkeypatch.setitem(
        encounter_data.ENCOUNTERS, original.id, replace(original, drama_roll=spec)
    )
    session = _start(original.id)
    result = drama_roll.roll_drama_encounter(session, original.id, lambda low, high: 2)
    assert result.success
    assert result.reveal_target is False
    assert result.target == 3

    session = _start(original.id)
    result = drama_roll.roll_drama_encounter(session, original.id, lambda low, high: 3)
    assert not result.success


def test_percentile_roll_combines_tens_and_ones_with_zero_as_one_hundred():
    session = _start("test_percentile")
    rolls = iter((1, 10))
    result = drama_roll.roll_drama_encounter(
        session, "test_percentile", lambda low, high: next(rolls)
    )
    assert result.value == 100
    assert result.roll_text == "00 + 10 (0) = 100"
    assert result.success

    session = _start("test_percentile")
    rolls = iter((5, 7))
    result = drama_roll.roll_drama_encounter(
        session, "test_percentile", lambda low, high: next(rolls)
    )
    assert result.value == 47
    assert result.roll_text == "40 + 7 = 47"
    assert not result.success


def test_drama_roll_rejects_bad_die_results_and_cannot_resolve_generically():
    session = _start("test_d6")
    with pytest.raises(ValueError, match="outside its range"):
        drama_roll.roll_drama_encounter(session, "test_d6", lambda low, high: high + 1)
    assert session.active_encounter_id == "test_d6"
    assert not encounter_rules.resolve_encounter(session, "resolve")


def test_drama_encounter_is_completed_only_after_a_roll():
    session = _start("test_d4")
    assert not drama_roll.complete_drama_encounter(session, "test_d4")
    assert session.active_encounter_id == "test_d4"
    drama_roll.roll_drama_encounter(session, "test_d4", lambda low, high: 4)
    assert drama_roll.complete_drama_encounter(session, "test_d4")
    assert session.active_encounter_id is None
    assert "test_d4" in session.completed_encounters
    assert session.drama_roll_result is None


@pytest.mark.parametrize(
    "change",
    [
        lambda drama: drama.update(die="d13"),
        lambda drama: drama.update(target=True),
        lambda drama: drama.update(target=0),
        lambda drama: drama.update(comparison="equal"),
        lambda drama: drama.update(reveal_target="no"),
        lambda drama: drama.update(extra="field"),
    ],
)
def test_invalid_drama_roll_data_is_rejected(tmp_path, change):
    data = json.loads(encounter_data.ENCOUNTER_DATA_PATH.read_text(encoding="utf-8"))
    definition = next(item for item in data["encounters"] if item["id"] == "test_d4")
    change(definition["drama_roll"])
    path = tmp_path / "encounters.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError):
        encounter_data.load_encounters(path)
