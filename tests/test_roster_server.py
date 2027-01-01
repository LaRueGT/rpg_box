"""Server-side party assignment, deletion, and character sheets."""

from client_support import connect, party_of
from model.character import Character
from model.game_session import GameSession
from model.item import EquipmentSlot, Item, ItemType
from model.party import Party
from model.pcclass import PCClass
from model.race import Race
from protocol.requests import AssignParty, DeleteCharacters
from rules import equipment_rules, leveling_rules


def _setup(count=3):
    roster = []
    for index in range(count):
        character = Character()
        character.name = f"Hero {index}"
        roster.append(character)
    party = Party()
    client = connect(GameSession(party), roster)
    return roster, party, client, tuple(member.id for member in client.state.roster)


def test_assign_party_keeps_roster_order():
    roster, party, client, ids = _setup()
    response = client.send(AssignParty((ids[2], ids[0])))
    assert response.accepted
    assert party.members == [roster[0], roster[2]]
    assert [member.id for member in response.state.party] == [ids[0], ids[2]]
    assert client.send(AssignParty(())).accepted and not party.members


def test_invalid_assignments_change_nothing():
    roster, party, client, ids = _setup(9)
    assert client.state.max_party_size == 8
    client.send(AssignParty((ids[0],)))
    for chosen in (ids, (ids[1], ids[1]), (ids[1], "character-999")):
        response = client.send(AssignParty(chosen))
        assert not response.accepted and response.error
        assert party.members == [roster[0]]


def test_deletion_spares_party_members():
    roster, party, client, ids = _setup()
    client.send(AssignParty((ids[0],)))
    assert not client.send(DeleteCharacters((ids[1], ids[0]))).accepted
    assert len(roster) == 3
    response = client.send(DeleteCharacters((ids[1],)))
    assert [member.id for member in response.state.roster] == [ids[0], ids[2]]
    assert not client.send(DeleteCharacters((ids[1],))).accepted


def test_sheet_derives_values_without_changing_the_character():
    hero = Character()
    hero.name, hero.char_race, hero.char_classes = (
        "Ada",
        Race.HalfElf,
        [PCClass.Fighter],
    )
    hero.strength, hero.dexterity = 16, 13
    hero.max_hp, hero.damage_taken = 8, 3
    armor = hero.inventory.add(Item("Chainmail", 400, item_type=ItemType.ARMOR))
    equipment_rules.equip_item(hero, armor, EquipmentSlot.BODY_ARMOR)
    client = connect(GameSession(party_of(hero)), [hero, Character()])

    (sheet,) = client.character_sheets("party")
    assert (sheet.member.name, sheet.member.current_hp) == ("Ada", 5)
    assert sheet.member.armor_class == hero.armor_class
    assert (sheet.race, sheet.alignment, sheet.classes) == (
        "Half-Elf",
        None,
        ("Fighter",),
    )
    assert (sheet.melee_bonus, sheet.missile_bonus) == (2, 1)
    assert sheet.abilities[0].score == 16 and sheet.abilities[1].modifier is None
    assert sheet.saving_throws == leveling_rules.saving_throws_for(hero)
    assert hero.saving_throws["breath"] is None
    assert {e.slot: e.item_name for e in sheet.equipment}["BODY_ARMOR"] == "Chainmail"
    assert (sheet.encumbrance, sheet.movement_rate) == (400, 120)
    assert len(client.character_sheets()) == 2
