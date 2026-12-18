"""DirectGUI item manager; game decisions remain in rules modules."""

from direct.gui.DirectGui import DirectButton, DirectLabel
from direct.showbase.DirectObject import DirectObject
from direct.showbase.MessengerGlobal import messenger
from model.item import EquipmentSlot, Item, ItemType
from rules.equipment_rules import (
    EquipmentError,
    drop_item,
    equip_item,
    transfer_item,
    validate_encumbrance,
)


class ItemManagement(DirectObject):
    SHOP_ITEMS = (
        Item("Dagger", 10, 3, ItemType.WEAPON),
        Item("Sword", 60, 10, ItemType.WEAPON),
        Item("Two-handed sword", 150, 15, ItemType.WEAPON, two_handed=True),
        Item("Leather", 200, 20, ItemType.ARMOR),
        Item("Chainmail", 400, 75, ItemType.ARMOR),
        Item("Plate mail", 500, 60, ItemType.ARMOR),
        Item("Shield", 100, 10, ItemType.SHIELD),
        Item("Ring of protection", 1, 100, ItemType.RING, {"AC": -1}),
        Item(
            "Backpack",
            20,
            5,
            ItemType.MISC,
            container_capacity=400,
            container_size="small",
        ),
    )

    def __init__(self, base, ui, characters, available_items=None, done_event="main_menu_requested"):
        """Use a mutable iterable with remove() for finite available items.

        When available_items is None, the unlimited test shop remains available.
        """
        super().__init__()
        self.base_window, self.ui = base, ui
        self.available_items = available_items
        self.done_event = done_event
        self.characters = list(characters)
        self.selected_index = 0
        self.selected_character = self.characters[0] if self.characters else None
        self.page_frame = ui.make_grid_paper_page("item_management")
        self.content = ui.make_content_frame(
            frame_color=ui.PANEL, frame_size=(-1.18, 1.18, -0.70, 0.70)
        )
        self.status = DirectLabel(
            parent=self.content,
            text="",
            text_font=ui.label_font,
            text_scale=0.04,
            pos=(-1.08, 0, 0.58),
            frameColor=(0, 0, 0, 0),
        )
        self.buttons = ui.make_button_row(frame_color=(0, 0, 0, 0))
        self.accept("escape", self.handle_back)

    def display(self):
        self.refresh()

    def refresh(self):
        # Refreshing the inventory must not append another copy of the Back
        # button to the persistent bottom bar.
        self.buttons.clear_items()
        for child in list(self.content.getChildren()):
            if child != self.status:
                child.removeNode()
        back = DirectButton(
            parent=self.buttons,
            text="[B] Back" if self.available_items is None else "Leave remaining",
            scale=self.ui.BUTTON if self.available_items is None else self.ui.SMALL,
            text_font=self.ui.label_font,
            command=self.handle_back,
        )
        self.buttons.addItem(back)
        if len(self.characters) > 1:
            for text, step in (("Previous character", -1), ("Next character", 1)):
                button = DirectButton(
                    parent=self.buttons,
                    text=text,
                    scale=self.ui.SMALL,
                    text_font=self.ui.label_font,
                    command=self.select_character,
                    extraArgs=[step],
                )
                self.buttons.addItem(button)
        char = self.selected_character
        if char is None:
            self.status["text"] = "No characters available."
            return
        lines = [
            f"{char.name or 'Unnamed'}  ITEM MANAGEMENT",
            "",
            "Item                         Location",
        ]
        lines += [
            f"{i.name[:27]:<27} {char.inventory.location_of(i)}" for i in char.inventory
        ]
        lines += [
            "",
            f"Encumbrance: {char.encumbrance}/{char.carrying_capacity} coins",
            f"Movement: {char.movement_rate}",
        ]
        self.status["text"] = "\n".join(lines)
        for index, item in enumerate(char.inventory.items):
            y = 0.32 - index * 0.075
            self._button(f"Equip {item.name}", self.handle_equip, item).setPos(
                -0.62, 0, y
            )
            self._button("Drop", self.handle_drop, item).setPos(0.35, 0, y)
            if len(self.characters) > 1:
                self._button("Give", self.handle_transfer, item).setPos(0.62, 0, y)
        DirectLabel(
            parent=self.content,
            text="TEST SHOP" if self.available_items is None else "AVAILABLE ITEMS",
            text_font=self.ui.label_font,
            text_scale=0.04,
            pos=(-1.08, 0, -0.40),
            frameColor=(0, 0, 0, 0),
        )
        items = self.SHOP_ITEMS if self.available_items is None else self.available_items
        for index, item in enumerate(items):
            self._button(f"Take {item.name}", self.handle_shop, item).setPos(
                -0.72 + (index % 3) * 0.55, 0, -0.50 - (index // 3) * 0.065
            )

    def select_character(self, step):
        self.selected_index = (self.selected_index + step) % len(self.characters)
        self.selected_character = self.characters[self.selected_index]
        self.refresh()

    def _button(self, text, command, item):
        return DirectButton(
            parent=self.content,
            text=f"[{text[0]}] {text[1:]}",
            scale=self.ui.SMALL,
            text_font=self.ui.label_font,
            frameSize=(-6.0, 6.0, -1.0, 1.0),
            command=command,
            extraArgs=[item],
        )

    def _message(self, text):
        self.status["text"] = text

    def handle_equip(self, item):
        slots = {
            ItemType.WEAPON: EquipmentSlot.MAIN_HAND,
            ItemType.ARMOR: EquipmentSlot.BODY_ARMOR,
            ItemType.SHIELD: EquipmentSlot.OFF_HAND,
            ItemType.RING: EquipmentSlot.RING_1,
        }
        try:
            equip_item(self.selected_character, item, slots[item.item_type])
            self.refresh()
        except (EquipmentError, KeyError) as exc:
            self._message(str(exc))

    def handle_drop(self, item):
        drop_item(self.selected_character, item)
        self.refresh()

    def handle_transfer(self, item):
        target = next(
            (c for c in self.characters if c is not self.selected_character), None
        )
        if target:
            try:
                transfer_item(self.selected_character, target, item)
                self.refresh()
            except EquipmentError as exc:
                self._message(str(exc))

    def handle_shop(self, template):
        if self.selected_character is None:
            return
        if self.available_items is not None:
            if template not in self.available_items:
                return
            item = template
        else:
            item = Item(
                template.name,
                template.weight,
                template.gold_value,
                template.item_type,
                dict(template.stat_modifiers),
                template.quantity,
                template.two_handed,
                template.container_capacity,
                template.container_size,
            )
        try:
            self.selected_character.inventory.add(item)
            try:
                validate_encumbrance(self.selected_character)
                if self.available_items is not None:
                    self.available_items.remove(item)
            except Exception:
                self.selected_character.inventory.remove(item)
                raise
            self.refresh()
        except (ValueError, EquipmentError) as exc:
            self._message(str(exc))

    def handle_back(self):
        self.ignore("escape")
        messenger.send(self.done_event)
