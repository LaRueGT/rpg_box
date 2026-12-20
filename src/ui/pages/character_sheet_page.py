"""Character sheet display used by the main-menu View Character action."""

from direct.gui.DirectGui import DirectFrame, DirectLabel
from direct.gui.DirectOptionMenu import DirectOptionMenu
from direct.showbase.DirectObject import DirectObject
from direct.showbase.MessengerGlobal import messenger
from panda3d.core import TextNode

from rules import ability_rules, leveling_rules
from rules.character_creation import ABILITY_ATTRS


class CharacterSheet(DirectObject):
    """Display the currently selected character and allow switching characters."""

    SAVE_LABELS = (
        ("death_poison", "Death / Poison"),
        ("wands", "Wands"),
        ("paralysis_petrify", "Paralysis / Petrify"),
        ("breath", "Breath"),
        ("spells_rods_staves", "Spells / Rods / Staves"),
    )

    def __init__(self, base, ui, character_list, selected_character=None,
                 back_event="main_menu_requested", allow_items=True):
        super().__init__()
        self.base_window = base
        self.ui = ui
        self.characters = list(character_list)
        self.selected_character = (selected_character if selected_character in self.characters
                                   else self.characters[0] if self.characters else None)
        self.back_event = back_event
        self.allow_items = allow_items

        self.page_frame = DirectFrame(parent=ui.base_frame, frameColor=(.95, .92, .84, 1),
                                      frameSize=ui.SAFE)
        self._make_panel((-1.22, 1.22, -.84, .85), (.30, .23, .15, 1))
        self._make_panel((-1.21, 1.21, -.83, .84), (.97, .95, .89, 1))
        self.title_label = self._make_label(self.page_frame, .065, (-1.13, 0, .73))
        self.identity_label = self._make_label(self.page_frame, .038, (-1.13, 0, .63))
        self._section("COMBAT", (-1.14, -.39, .03, .51))
        self._section("ABILITY SCORES", (-.35, .37, .03, .51))
        self._section("SAVING THROWS", (.41, 1.14, .03, .51))
        self._section("EQUIPMENT", (-1.14, -.01, -.61, -.01))
        self._section("MONEY & MOVEMENT", (.03, 1.14, -.61, -.01))
        self.combat_label = self._make_label(self.page_frame, .037, (-1.10, 0, .40))
        self.hp_outline = self._make_label(self.page_frame, .037, (-1.10, 0, .40))
        self.hp_label = self._make_label(self.page_frame, .037, (-1.10, 0, .40))
        self.hp_max_label = self._make_label(self.page_frame, .037, (-1.10, 0, .40))
        self.hp_outline["text_shadow"] = ui.INK
        self.hp_outline.component("text0").textNode.setShadow(.09, -.09)
        self.hp_outline.hide()
        self.ability_label = self._make_label(self.page_frame, .037, (-.31, 0, .40))
        self.saving_label = self._make_label(self.page_frame, .034, (.45, 0, .40))
        self.inventory_label = self._make_label(self.page_frame, .037, (-1.10, 0, -.12))
        self.money_label = self._make_label(self.page_frame, .037, (.07, 0, -.12))
        self.button_frame = ui.make_button_row(parent=self.page_frame)
        self.button_frame.setPos(-1.16, 0, -.73)
        self.accept("escape", self.handle_back)

    def display_character_sheet(self):
        """Create the picker and render the first available character."""
        if self.characters:
            choices = [f"{index + 1}. {(character.name or 'Unnamed')[:22]}"
                       for index, character in enumerate(self.characters)]
            self.character_picker = DirectOptionMenu(
                parent=self.page_frame, items=choices,
                initialitem=self.characters.index(self.selected_character),
                text_font=self.ui.label_font, scale=.035, pos=(.48, 0, .72),
                frameColor=(.88, .83, .72, 1),
                command=lambda choice: self.select_character(self.characters[choices.index(choice)]),
            )

        back_button = self.ui.make_button(
            self.button_frame, "[B] Back" if not self.allow_items else "[B] Back to Menu", self.handle_back)
        self.button_frame.addItem(back_button)
        if self.allow_items:
            items_button = self.ui.make_button(self.button_frame, "[M] Manage Items", self.handle_items)
            self.button_frame.addItem(items_button)
        self.refresh_sheet()

    def _make_panel(self, frame_size, color):
        DirectFrame(
            parent=self.page_frame, frameColor=color,
            frameSize=frame_size, pos=(0, 0, 0),
        )

    def _section(self, title, bounds):
        left, right, bottom, top = bounds
        self._make_panel(bounds, (.43, .35, .25, 1))
        self._make_panel((left + .003, right - .003, bottom + .003, top - .003),
                         (.97, .95, .89, 1))
        self._make_panel((left, right, top - .065, top), (.35, .27, .19, 1))
        label = self._make_label(self.page_frame, .032, (left + .025, 0, top - .048))
        label["text"] = title
        label["text_fg"] = (1, .97, .89, 1)

    def _make_label(self, parent, scale, pos):
        return DirectLabel(
            parent=parent, text="", text_font=self.ui.label_font,
            text_scale=(scale, scale),
            text_align=TextNode.ALeft, text_pos=(0, 0), pos=pos,
            text_fg=self.ui.INK, frameColor=(0, 0, 0, 0),
        )

    def select_character(self, character):
        self.selected_character = character
        self.refresh_sheet()

    def _fit_text(self):
        for label, scale, width, height in (
            (self.title_label, .065, 1.52, .08),
            (self.identity_label, .038, 2.25, .06),
            (self.combat_label, .037, .67, .35),
            (self.ability_label, .037, .64, .35),
            (self.saving_label, .034, .65, .35),
            (self.inventory_label, .037, 1.05, .46),
            (self.money_label, .037, 1.03, .46),
        ):
            node = label.component("text0").textNode
            width_scale = width / node.getWidth() if node.getWidth() else scale
            height_scale = height / node.getHeight() if node.getHeight() else scale
            fitted = min(scale, width_scale, height_scale)
            label["text_scale"] = (fitted, fitted)

    def refresh_sheet(self):
        character = self.selected_character
        if character is None:
            self.title_label["text"] = "CHARACTER SHEET"
            self.identity_label["text"] = ""
            self.combat_label["text"] = "No characters have been created yet."
            self.hp_label["text"] = ""
            self.hp_max_label["text"] = ""
            self.hp_outline.hide()
            self.ability_label["text"] = ""
            self.inventory_label["text"] = ""
            self.saving_label["text"] = ""
            self.money_label["text"] = ""
            self._fit_text()
            return

        # Characters created by the current chargen flow already have these
        # values. Recalculate saves here as a safe fallback for older objects.
        if character.char_classes:
            leveling_rules.update_saving_throws(character)

        abilities = self._ability_lines(character)
        saves = self._saving_throw_lines(character)
        classes = ", ".join(str(value) for value in character.char_classes) or "None"
        levels = ", ".join(str(value) for value in character.level) or "1"
        race = str(character.char_race) if character.char_race else "-"
        alignment = str(character.char_alignment) if character.char_alignment else "-"
        ac = character.armor_class

        self.title_label["text"] = character.name or "Unnamed"
        self.identity_label["text"] = f"{race}   |   {alignment}   |   {classes}   |   Level {levels}"
        self.combat_label["text"] = (
            "HP: \n"
            f"Armor Class: {ac}\n"
            f"THAC0: {character.thaco}\n"
            f"Melee bonus: {self._modifier(character.strength)}\n"
            f"Missile bonus: {self._modifier(character.dexterity)}"
        )
        self.ability_label["text"] = abilities
        self.saving_label["text"] = saves
        self.inventory_label["text"] = self._equipment_lines(character)
        self.money_label["text"] = (
            "Encumbrance\n"
            f"{character.encumbrance}/{character.carrying_capacity} coins\n"
            f"Movement: {character.movement_rate}"
        )
        self._fit_text()
        self._refresh_hp(character)

    def _refresh_hp(self, character):
        current = str(character.current_hp)
        maximum = f"/{character.max_hp}"
        wounded = character.max_hp > 0 and character.current_hp * 2 <= character.max_hp
        color = (1, 0, 0, 1) if character.current_hp * 4 <= character.max_hp else (1, 1, 0, 1)
        self.hp_label["text"] = current
        self.hp_label["text_fg"] = color if wounded else self.ui.INK
        self.hp_label["text_shadow"] = color if wounded else self.ui.INK
        self.hp_label.component("text0").textNode.setShadow(.04 if wounded else 0, 0)
        self.hp_outline["text"] = current
        self.hp_outline.show() if wounded else self.hp_outline.hide()
        self.hp_max_label["text"] = maximum

        measure = TextNode("hp-measure")
        measure.setFont(self.ui.label_font)
        measure.setText(f"HP: {current}{maximum}")
        scale = min(self.combat_label["text_scale"][0], .67 / measure.getWidth())
        self.combat_label["text_scale"] = (scale, scale)
        measure.setText("HP: ")
        x = -1.10 + measure.getWidth() * scale
        for label in (self.hp_outline, self.hp_label, self.hp_max_label):
            label["text_scale"] = (scale, scale)
        self.hp_outline.setX(x)
        self.hp_label.setX(x)
        measure.setText(current)
        self.hp_max_label.setX(x + measure.getWidth() * scale)

    @staticmethod
    def _equipment_lines(character):
        return "\n".join(
            f"{slot.value.replace('_', ' '):<12}: {item.name if item else '-'}"
            for slot, item in character.inventory.equipped.items()
        )

    @staticmethod
    def _modifier(score):
        try:
            value = ability_rules.ability_modifier(score)
        except (TypeError, ValueError):
            return "-"
        return f"{value:+d}"

    @classmethod
    def _armor_class(cls, character):
        try:
            return ability_rules.armor_class(character.dexterity)
        except (TypeError, ValueError):
            return "-"

    @classmethod
    def _ability_lines(cls, character):
        return "\n".join(
            f"{name[:3].upper():<4} {getattr(character, attr):>2}  {cls._modifier(getattr(character, attr)):>2}"
            for name, attr in ABILITY_ATTRS.items()
        )

    @staticmethod
    def _saving_throw_lines(character):
        return "\n".join(
            f"{label:<24} {character.saving_throws.get(key, '-') or '-'}"
            for key, label in CharacterSheet.SAVE_LABELS
        )

    def handle_back(self):
        self.ignore("escape")
        messenger.send(self.back_event)

    def handle_items(self):
        messenger.send("item_management_requested")
