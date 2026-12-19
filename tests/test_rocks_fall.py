import pytest

from model.character import Character
from model.game_session import GameSession
from model.item import EquipmentSlot, Item, ItemType
from model.party import Party
from rules import adventure, encounters
from rules.equipment_rules import equip_item


def test_rocks_attack_uses_equipped_armor_and_updates_party():
    party = Party()
    for armor in (None, "Plate mail"):
        member = Character()
        member.max_hp = 10
        member.saving_throws["breath"] = 15
        if armor:
            item = member.inventory.add(Item(armor, 0, item_type=ItemType.ARMOR))
            equip_item(member, item, EquipmentSlot.BODY_ARMOR)
        party.members.append(member)
    game = GameSession(party)
    # THAC0 19: a 12 hits AC 9 but misses AC 3.
    rolls = iter((2, 12, 14, 6, 2, 12))
    encounters.enter_encounter(game, "rocks_fall", roll_die=lambda low, high: next(rolls))
    assert [member.current_hp for member in game.party.members] == [4, 10]
    assert "AC 3" in game.encounter_report


def test_rocks_fall_rolls_for_each_member_and_only_once(monkeypatch):
    party = Party()
    for name in ("Missed", "Saved", "Failed"):
        character = Character()
        character.name = name
        character.max_hp = 10
        character.saving_throws["breath"] = 15
        party.members.append(character)
    game = GameSession(party, area_id=adventure.FIRST_ROOM_ID, position=(2, 8))
    rolls = iter((1, 2, 20, 15, 5, 2, 20, 14, 6))
    monkeypatch.setattr(encounters, "randint", lambda low, high: next(rolls))

    assert adventure.move_forward(game).encounter_id == "rocks_fall"
    assert [member.current_hp for member in party.members] == [10, 8, 4]
    assert "Missed avoids" in game.encounter_report
    assert "Saved saves and takes 2" in game.encounter_report
    assert "Failed fails the save and takes 6" in game.encounter_report
    assert encounters.resolve_encounter(game, "resolve")
    game.facing = "south"
    assert adventure.move_forward(game).moved
    game.facing = "north"
    assert adventure.move_forward(game).encounter_id is None
    assert [member.current_hp for member in party.members] == [10, 8, 4]


def test_invalid_rocks_roll_does_not_apply_partial_damage():
    party = Party()
    for _ in range(2):
        member = Character()
        member.max_hp = 3
        member.saving_throws["breath"] = 15
        party.members.append(member)
    game = GameSession(party)
    rolls = iter((2, 20, 1, 6, 3))
    with pytest.raises(ValueError):
        encounters.enter_encounter(game, "rocks_fall", roll_die=lambda low, high: next(rolls))
    assert [member.current_hp for member in party.members] == [3, 3]
    assert game.active_encounter_id is None


def test_missing_save_target_and_zero_hit_points():
    party = Party()
    member = Character()
    member.max_hp = 2
    party.members.append(member)
    game = GameSession(party)
    rolls = iter((2, 20, 19, 6))
    assert encounters.enter_encounter(game, "rocks_fall", roll_die=lambda low, high: next(rolls))
    assert member.current_hp == 0
    assert "takes 6 damage" in game.encounter_report