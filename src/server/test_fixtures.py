"""Sample characters and session setup for the optional test pages."""

from copy import deepcopy

from model.alignment import Alignment
from model.character import Character
from model.game_session import GameSession
from model.inventory import Inventory
from model.item import EquipmentSlot, Item, ItemType
from model.pcclass import PCClass
from model.race import Race
from rules import adventure, combat_rules, equipment_rules, leveling_rules
from rules.character_creation import CharacterDraft


EXPLORATION_PARTY_SIZE = 4
EXPLORATION_ARMOR = ("Leather", "Chainmail", "Plate mail")


def make_test_character():
    character = Character()
    character.name = "Test Adventurer"
    character.gold = 20
    character.strength = 14
    character.intelligence = 12
    character.wisdom = 12
    character.dexterity = 13
    character.constitution = 14
    character.charisma = 12
    character.char_race = Race.Human
    character.gender = "Female"
    character.char_classes = [PCClass.Fighter]
    character.char_alignment = Alignment.Lawful
    character.level = [1]
    character.exp_factor = [1]
    character.exp_amount = [0]
    character.thaco = 19
    character.attack_values = combat_rules.get_attack_values(character.thaco)
    character.max_hp = 8
    character.hp_fraction = 0
    leveling_rules.update_saving_throws(character)
    character.inventory.add(Item("Dagger", 10, 3, ItemType.WEAPON))
    return character


def complete_test_character(character):
    for attribute, fallback in (
        ("strength", 14),
        ("intelligence", 12),
        ("wisdom", 12),
        ("dexterity", 13),
        ("constitution", 14),
        ("charisma", 12),
    ):
        value = getattr(character, attribute, None)
        if not isinstance(value, (int, float)) or value <= 0:
            setattr(character, attribute, fallback)
    if not getattr(character, "name", None):
        character.name = "Test Adventurer"
    if getattr(character, "char_race", None) is None:
        character.char_race = Race.Human
    if getattr(character, "char_alignment", None) is None:
        character.char_alignment = Alignment.Lawful
    if getattr(character, "gender", None) is None:
        character.gender = "Female"
    if not getattr(character, "char_classes", None):
        character.char_classes = [PCClass.Fighter]
    if not getattr(character, "level", None):
        character.level = [1] * len(character.char_classes)
    while len(character.level) < len(character.char_classes):
        character.level.append(1)
    if not getattr(character, "exp_factor", None):
        character.exp_factor = [1] * len(character.char_classes)
    if not getattr(character, "exp_amount", None):
        character.exp_amount = [0] * len(character.char_classes)
    if not isinstance(getattr(character, "thaco", None), int):
        character.thaco = 19
    try:
        character.attack_values = combat_rules.get_attack_values(character.thaco)
    except KeyError:
        character.thaco = 19
        character.attack_values = combat_rules.get_attack_values(character.thaco)
    if (
        not isinstance(getattr(character, "max_hp", None), (int, float))
        or character.max_hp <= 0
    ):
        character.max_hp = 8
    if not hasattr(character, "hp_fraction"):
        character.hp_fraction = 0
    inventory = getattr(character, "inventory", None)
    if inventory is None or not hasattr(inventory, "add"):
        inventory = Inventory(owner=character)
        character.inventory = inventory
    inventory.owner = character
    if not inventory.items:
        inventory.add(Item("Dagger", 10, 3, ItemType.WEAPON))
    leveling_rules.update_saving_throws(character)


class TestSandbox:
    """Keep a disposable copy of the game while test pages are open."""

    def __init__(self, host):
        self._host = host
        self._original = None

    @property
    def active(self) -> bool:
        return self._original is not None

    def start(self) -> None:
        if self._original is None:
            self._original = (self._host.characters, self._host.session)
            self._host.characters, self._host.session = deepcopy(self._original)
        self._ensure_data()

    def restore(self) -> None:
        if self._original is not None:
            self._host.characters, self._host.session = self._original
            self._original = None

    def prepare(self, page: str, slot) -> None:
        self.start()
        if page == "ChargenP2":
            slot.draft = CharacterDraft.prepared(make_test_character())
        elif page in ("MatteMenu", "Exploration", "Combat"):
            self._host.session = GameSession(self._host.session.party)
            if page in ("Exploration", "Combat"):
                self._fill_exploration_party()
                adventure.apply_choice(
                    self._host.session, adventure.ENTER_ROOM_CHOICE
                )

    def _ensure_data(self) -> None:
        roster = self._host.characters
        party = self._host.session.party
        for member in party.members:
            if member not in roster:
                roster.append(member)
        if not roster:
            roster.append(make_test_character())
        if not party.members:
            party.members.append(roster[0])
        if not any(character not in party.members for character in roster):
            reserve = make_test_character()
            reserve.name = "Test Reserve"
            roster.append(reserve)
        for character in roster:
            complete_test_character(character)

    def _fill_exploration_party(self) -> None:
        roster = self._host.characters
        party = self._host.session.party
        while len(party.members) < EXPLORATION_PARTY_SIZE:
            character = make_test_character()
            character.name = f"Test Adventurer {len(party.members) + 1}"
            complete_test_character(character)
            armor_name = EXPLORATION_ARMOR[len(party.members) - 1]
            armor = character.inventory.add(
                Item(armor_name, 0, item_type=ItemType.ARMOR)
            )
            equipment_rules.equip_item(character, armor, EquipmentSlot.BODY_ARMOR)
            roster.append(character)
            party.members.append(character)
