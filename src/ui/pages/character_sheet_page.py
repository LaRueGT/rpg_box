"""Character sheet display used by the main-menu View Character action."""

from direct.showbase.DirectObject import DirectObject
from direct.showbase.MessengerGlobal import messenger
from panda3d.core import TextNode

from ui.layout import LayoutLoader, ui_layout_values
from ui.pages.paper_page import PaperPage


class CharacterSheet(PaperPage, DirectObject):
    """Display the currently selected character and allow switching characters."""

    SAVE_LABELS = (
        ("death_poison", "Death / Poison"),
        ("wands", "Wands"),
        ("paralysis_petrify", "Paralysis / Petrify"),
        ("breath", "Breath"),
        ("spells_rods_staves", "Spells / Rods / Staves"),
    )

    def __init__(self, base, ui, client, selected_id=None,
                 back_event="main_menu_requested", allow_items=True, group="roster"):
        super().__init__()
        self.base_window = base
        self.ui = ui
        self.client = client
        self.group = group
        self.selected_id = selected_id
        self._load()
        self.back_event = back_event
        self.allow_items = allow_items

        layout_values = ui_layout_values(ui)
        layout_values.update(self.paper_layout_values(ui))
        layout_values["base_window"] = base
        self.layout_loader = LayoutLoader(
            self,
            ui,
            values=layout_values,
            handlers={
                "handle_back": self.handle_back,
                "handle_items": self.handle_items,
            },
        )
        self.widgets = self.layout_loader.load("character_sheet.xml")
        self.page_frame = self.widgets["page_frame"]
        self.setup_paper_chrome(self.page_frame, selectable=True)
        self.title_label = self.widgets["title_label"]
        self.identity_label = self.widgets["identity_label"]
        self.combat_label = self.widgets["combat_label"]
        self.hp_outline = self.widgets["hp_outline"]
        self.hp_label = self.widgets["hp_label"]
        self.hp_max_label = self.widgets["hp_max_label"]
        self.hp_outline["text_shadow"] = ui.INK
        self.hp_outline.component("text0").textNode.setShadow(.09, -.09)
        self.hp_outline.hide()
        self.ability_label = self.widgets["ability_label"]
        self.saving_label = self.widgets["saving_label"]
        self.inventory_label = self.widgets["inventory_label"]
        self.money_label = self.widgets["money_label"]
        self.button_frame = self.widgets["button_frame"]
        self.back_button = self.widgets["back_button"]
        self.items_button = self.widgets["items_button"]
        self.accept("escape", self.handle_back)

    def _load(self):
        """Fetch current sheets, keeping the selection when it still exists."""
        self.characters = list(self.client.character_sheets(self.group))
        self.selected_character = next(
            (sheet for sheet in self.characters if sheet.member.id == self.selected_id),
            self.characters[0] if self.characters else None,
        )
        if self.selected_character is not None:
            self.selected_id = self.selected_character.member.id

    def paper_party_members(self):
        party = list(getattr(self.client.state, "party", ()) or ())
        if party:
            return party
        return [sheet.member for sheet in self.characters]

    def display_character_sheet(self):
        """Render the selected character and the party selector."""
        if not self.allow_items:
            self.back_button["text"] = "[B] Back"
            self.items_button.hide()
        self._sync_party_selection()
        self.refresh_sheet()

    def _sync_party_selection(self):
        members = self.paper_party_members()
        if self.selected_id is not None:
            for index, member in enumerate(members):
                if member.id == self.selected_id:
                    self.selected_member_index = index
                    break
        self._refresh_party_panel()

    def on_paper_party_selected(self, index):
        members = self.paper_party_members()
        if not members:
            return
        member = members[index]
        sheet = next(
            (entry for entry in self.characters if entry.member.id == member.id),
            None,
        )
        if sheet is not None:
            self.select_character(sheet)

    def select_character(self, character):
        self.selected_id = character.member.id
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
        self._load()
        sheet = self.selected_character
        if sheet is None:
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
            self._sync_party_selection()
            return

        character = sheet.member
        abilities = self._ability_lines(sheet)
        saves = self._saving_throw_lines(sheet)
        classes = ", ".join(sheet.classes) or "None"
        levels = ", ".join(str(value) for value in sheet.levels) or "1"
        race = sheet.race or "-"
        alignment = sheet.alignment or "-"
        ac = "-" if character.armor_class is None else character.armor_class

        self.title_label["text"] = character.name or "Unnamed"
        self.identity_label["text"] = f"{race}   |   {alignment}   |   {classes}   |   Level {levels}"
        self.combat_label["text"] = (
            "HP: \n"
            f"Armor Class: {ac}\n"
            f"THAC0: {sheet.thaco}\n"
            f"Melee bonus: {self._modifier(sheet.melee_bonus)}\n"
            f"Missile bonus: {self._modifier(sheet.missile_bonus)}"
        )
        self.ability_label["text"] = abilities
        self.saving_label["text"] = saves
        self.inventory_label["text"] = self._equipment_lines(sheet)
        self.money_label["text"] = (
            "Encumbrance\n"
            f"{sheet.encumbrance}/{sheet.carrying_capacity} coins\n"
            f"Movement: {sheet.movement_rate}"
        )
        self._fit_text()
        self._refresh_hp(character)
        self._sync_party_selection()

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
    def _equipment_lines(sheet):
        return "\n".join(
            f"{entry.slot.replace('_', ' '):<12}: {entry.item_name or '-'}"
            for entry in sheet.equipment
        )

    @staticmethod
    def _modifier(value):
        return "-" if value is None else f"{value:+d}"

    @classmethod
    def _ability_lines(cls, sheet):
        return "\n".join(
            f"{ability.name[:3].upper():<4} {ability.score:>2}  {cls._modifier(ability.modifier):>2}"
            for ability in sheet.abilities
        )

    @staticmethod
    def _saving_throw_lines(sheet):
        return "\n".join(
            f"{label:<24} {sheet.saving_throws.get(key, '-') or '-'}"
            for key, label in CharacterSheet.SAVE_LABELS
        )

    def handle_back(self):
        self.ignore("escape")
        messenger.send(self.back_event)

    def handle_items(self):
        messenger.send("item_management_requested")

    def destroy(self):
        self.ignoreAll()
        self.destroy_paper_chrome()
