"""Character creation as a draft that advances one validated step at a time.

Every step either applies or raises `ValueError` with a message for the player.
"""

from model import pcclass, race as race_rules
from model.alignment import Alignment
from model.character import Character
from model.pcclass import PCClass
from model.race import Race
from rules import combat_rules, dice, leveling_rules
from rules.dice import RollDie

ABILITY_NAMES = [
    "Strength",
    "Intelligence",
    "Wisdom",
    "Dexterity",
    "Constitution",
    "Charisma",
]

ABILITY_ATTRS = {
    "Strength": "strength",
    "Intelligence": "intelligence",
    "Wisdom": "wisdom",
    "Dexterity": "dexterity",
    "Constitution": "constitution",
    "Charisma": "charisma",
}

GENDERS = ("Male", "Female")
MODELS = ("fighter", "thief", "wizard", "cleric")
MAX_CLASSES = 3
MAX_NAME_LENGTH = 40
MIN_SCORE, MAX_SCORE = 3, 18
MIN_REDUCED_SCORE = 9
UNREDUCIBLE = ("Dexterity", "Constitution", "Charisma")

CHOOSE, ADJUST, ROLL_HP, NAME, DONE = "choose", "adjust", "roll_hp", "name", "done"


def roll_base_stats(roll_die: RollDie | None = None):
    return {
        ability_name: dice.roll(3, 6, roll_die=roll_die)
        for ability_name in ABILITY_NAMES
    }


def apply_base_stats(character: Character, base_stats):
    for ability_name, attr_name in ABILITY_ATTRS.items():
        setattr(character, attr_name, base_stats[ability_name])


def apply_race_modifiers(character: Character, base_stats, stat_mods):
    """Apply racial modifiers, keeping every score inside the 3-18 range."""
    for ability_name, modifier in zip(ABILITY_NAMES, stat_mods):
        score = base_stats[ability_name] + modifier
        setattr(
            character,
            ABILITY_ATTRS[ability_name],
            max(MIN_SCORE, min(MAX_SCORE, score)),
        )


def get_base_stats(character: Character):
    return {
        ability_name: getattr(character, attr_name)
        for ability_name, attr_name in ABILITY_ATTRS.items()
    }


def calculate_exp_factors(character: Character, selected_classes):
    return [
        pcclass.prime_requisite_factor(
            cls,
            character.strength,
            character.dexterity,
            character.constitution,
            character.intelligence,
            character.wisdom,
            character.charisma,
        )
        for cls in selected_classes
    ]


def _lookup(enum, name, what):
    try:
        return enum[name]
    except KeyError:
        raise ValueError(f"Unknown {what}.") from None


def _require(condition, message):
    if not condition:
        raise ValueError(message)


class CharacterDraft:
    """One character in progress."""

    def __init__(self):
        self.character = Character()
        self.stage = CHOOSE
        self.rolled: dict[str, int] | None = None
        self.unadjusted: dict[str, int] = {}
        self.points = 0

    @classmethod
    def prepared(cls, character: Character) -> "CharacterDraft":
        """Start at the adjustment step from an existing character (test pages)."""
        draft = cls()
        draft.rolled = get_base_stats(character)
        draft.character = character
        draft.stage = ADJUST
        draft.unadjusted = get_base_stats(character)
        character.max_hp, character.hp_fraction = 0, 0
        return draft

    def _at(self, *stages):
        _require(self.stage in stages, "That is not possible at this step.")

    def _scores(self):
        return [getattr(self.character, attr) for attr in ABILITY_ATTRS.values()]

    # --- first step: roll and choose ---------------------------------------

    def roll_abilities(self, roll_die: RollDie | None = None):
        self._at(CHOOSE)
        _require(self.rolled is None, "Ability scores have already been rolled.")
        self.rolled = roll_base_stats(roll_die)
        apply_base_stats(self.character, self.rolled)

    def race_allowed(self, option: Race) -> bool:
        return self.rolled is not None and race_rules.meets_requirements(
            option, *(self.rolled[name] for name in ABILITY_NAMES)
        )

    def choose_race(self, name: str):
        self._at(CHOOSE)
        option = _lookup(Race, name, "race")
        _require(self.race_allowed(option), "That race is not available.")
        if option is self.character.char_race:
            return
        self.character.char_race = option
        apply_race_modifiers(
            self.character, self.rolled, race_rules.get_stat_mods(option)
        )
        self.character.char_classes = []

    def choose_alignment(self, name: str):
        self._at(CHOOSE)
        option = _lookup(Alignment, name, "alignment")
        _require(self.rolled is not None, "Roll ability scores first.")
        if option is not self.character.char_alignment:
            self.character.char_alignment = option
            self.character.char_classes = []

    def choose_gender(self, gender: str):
        self._at(CHOOSE)
        _require(self.rolled is not None, "Roll ability scores first.")
        _require(gender in GENDERS, "Unknown gender.")
        self.character.gender = gender

    @property
    def classes_open(self) -> bool:
        return (
            self.character.char_race is not None
            and self.character.char_alignment is not None
        )

    def class_allowed(self, option: PCClass) -> bool:
        return self.classes_open and pcclass.meets_requirements(
            option,
            self.character.char_race,
            self.character.char_alignment,
            *self._scores(),
        )

    def class_selectable(self, option: PCClass) -> bool:
        chosen = self.character.char_classes
        return self.class_allowed(option) and (
            option in chosen or len(chosen) < MAX_CLASSES
        )

    def set_class(self, name: str, selected: bool):
        self._at(CHOOSE)
        option = _lookup(PCClass, name, "class")
        chosen = list(self.character.char_classes)
        if selected and option not in chosen:
            _require(self.class_selectable(option), "That class is not available.")
            chosen.append(option)
        elif not selected and option in chosen:
            chosen.remove(option)
        self.character.char_classes = sorted(chosen, key=str)

    @property
    def choices_complete(self) -> bool:
        return bool(
            self.rolled is not None
            and self.classes_open
            and self.character.gender is not None
            and self.character.char_classes
        )

    def confirm_choices(self):
        self._at(CHOOSE)
        _require(
            self.choices_complete,
            "Roll scores and choose a race, alignment, gender, and class first.",
        )
        self._derive()
        self.unadjusted = get_base_stats(self.character)
        self.stage = ADJUST

    def _derive(self):
        character = self.character
        count = len(character.char_classes)
        character.level = [1] * count
        character.exp_amount = [0] * count
        character.exp_factor = calculate_exp_factors(character, character.char_classes)
        character.attack_values = dict(combat_rules.get_attack_values(character.thaco))
        leveling_rules.update_saving_throws(character)

    # --- second step: trade points between abilities -----------------------

    def score(self, ability: str) -> int:
        return getattr(self.character, ABILITY_ATTRS[ability])

    def can_raise(self, ability: str) -> bool:
        return (
            self.stage == ADJUST
            and self.points > 0
            and self.score(ability) < MAX_SCORE
            and any(
                pcclass.is_prime_requisite(cls, ABILITY_ATTRS[ability])
                for cls in self.character.char_classes
            )
        )

    def can_lower(self, ability: str) -> bool:
        return (
            self.stage == ADJUST
            and ability not in UNREDUCIBLE
            and self.score(ability) - 2 >= MIN_REDUCED_SCORE
            and pcclass.can_reduce(self.character.char_classes, ABILITY_ATTRS[ability])
        )

    def adjust(self, ability: str, up: bool):
        """Lower a score by 2 to gain a point, or spend a point to raise one."""
        self._at(ADJUST)
        _require(ability in ABILITY_ATTRS, "Unknown ability.")
        attr = ABILITY_ATTRS[ability]
        current = self.score(ability)
        if up:
            _require(self.can_raise(ability), f"{ability} cannot be raised.")
            # Raising a lowered score gives back the 2 points it cost.
            gain = 2 if current < self.unadjusted[ability] else 1
            setattr(self.character, attr, current + gain)
            self.points -= 1
        else:
            _require(self.can_lower(ability), f"{ability} cannot be lowered.")
            setattr(self.character, attr, current - 2)
            self.points += 1

    def reset_adjustments(self):
        self._at(ADJUST)
        apply_base_stats(self.character, self.unadjusted)
        self.points = 0

    def confirm_adjustments(self):
        self._at(ADJUST)
        _require(self.points == 0, "Spend the remaining points or reset them.")
        self._derive()
        self.stage = ROLL_HP

    # --- final steps --------------------------------------------------------

    def roll_hit_points(self, roll_die: RollDie | None = None):
        self._at(ROLL_HP)
        leveling_rules.roll_hp_for_character(self.character, roll_die)
        self.stage = NAME

    def choose_model(self, model: str):
        self._at(ADJUST, ROLL_HP, NAME)
        _require(model in MODELS, "Unknown model.")
        self.character.model = model

    def finish(self, name: str) -> Character:
        self._at(NAME)
        name = name.strip()
        _require(name, "Enter a name.")
        _require(
            len(name) <= MAX_NAME_LENGTH, f"Use at most {MAX_NAME_LENGTH} characters."
        )
        _require(name.isprintable(), "That name contains unsupported characters.")
        self.character.name = name
        self.stage = DONE
        return self.character
