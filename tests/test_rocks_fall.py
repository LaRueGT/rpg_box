import pytest
from dataclasses import replace

from model.character import Character
from model.encounter import SavingThrowDamage
from model.game_session import GameSession
from model.party import Party
from model.saving_throw import SavingThrow
from model.pcclass import PCClass
from rules import adventure, dice, encounter_data, encounter_rules, leveling_rules


def test_rocks_fall_rolls_for_each_member_and_only_once(monkeypatch):
    party = Party()
    for name in ("Saved", "Failed", "Above"):
        character = Character()
        character.name = name
        character.max_hp = 10
        character.saving_throws["paralysis_petrify"] = 15
        character.saving_throws["breath"] = 20
        party.members.append(character)
    game = GameSession(party, area_id=adventure.FIRST_ROOM_ID, position=(2, 8))
    rolls = iter((15, 14, 4, 16))
    monkeypatch.setattr(dice, "default_roll_die", lambda low, high: next(rolls))

    assert adventure.move_forward(game).encounter_id == "rocks_fall"
    assert [member.current_hp for member in party.members] == [10, 6, 10]
    assert "Saved" in game.encounter_report and "15" in game.encounter_report
    assert "Failed" in game.encounter_report and "14" in game.encounter_report
    assert "takes 4 damage" in game.encounter_report
    assert "Above" in game.encounter_report and "16" in game.encounter_report
    assert encounter_rules.resolve_encounter(game, "resolve")
    game.facing = "south"
    assert adventure.move_forward(game).moved
    game.facing = "north"
    assert adventure.move_forward(game).encounter_id is None
    assert [member.current_hp for member in party.members] == [10, 6, 10]


def test_invalid_rocks_roll_does_not_apply_partial_damage():
    party = Party()
    for _ in range(2):
        member = Character()
        member.max_hp = 3
        member.saving_throws["paralysis_petrify"] = 15
        party.members.append(member)
    game = GameSession(party)
    rolls = iter((1, 4, 21))
    with pytest.raises(ValueError):
        encounter_rules.enter_encounter(game, "rocks_fall", roll_die=lambda low, high: next(rolls))
    assert [member.current_hp for member in party.members] == [3, 3]
    assert game.active_encounter_id is None


def test_missing_save_target_and_zero_hit_points():
    party = Party()
    member = Character()
    member.max_hp = 2
    party.members.append(member)
    game = GameSession(party)
    rolls = iter((19, 4))
    assert encounter_rules.enter_encounter(game, "rocks_fall", roll_die=lambda low, high: next(rolls))
    assert member.current_hp == 0
    assert "takes 4 damage" in game.encounter_report


def test_level_change_updates_rock_save():
    member = Character()
    member.name = "Fighter"
    member.max_hp = 10
    member.char_classes = [PCClass.Fighter]
    leveling_rules.update_saving_throws(member)
    party = Party()
    party.members.append(member)
    game = GameSession(party)
    rolls = iter((13, 1, 13))
    encounter_rules.enter_encounter(game, "rocks_fall", roll_die=lambda low, high: next(rolls))
    assert member.current_hp == 9
    encounter_rules.resolve_encounter(game, "resolve")
    leveling_rules.set_class_level(member, 0, 4)
    encounter_rules.enter_encounter(game, "rocks_fall", allow_completed=True, roll_die=lambda low, high: next(rolls))
    assert member.current_hp == 9
    assert "13" in game.encounter_report and "12" in game.encounter_report


def test_other_encounter_can_use_different_save_and_damage(monkeypatch):
    effect = SavingThrowDamage(SavingThrow.WANDS, sides=6, count=2, modifier=1)
    definition = replace(encounter_data.ENCOUNTERS["test_guard"], id="other", saving_throw_damage=effect)
    monkeypatch.setitem(encounter_data.ENCOUNTERS, "other", definition)
    member = Character()
    member.max_hp = 20
    member.saving_throws["wands"] = 15
    member.saving_throws["paralysis_petrify"] = 2
    party = Party()
    party.members.append(member)
    rolls = iter((14, 2, 6))
    game = GameSession(party)
    encounter_rules.enter_encounter(game, "other", roll_die=lambda low, high: next(rolls))
    assert member.current_hp == 11
    assert "wands save 14 vs 15" in game.encounter_report