"""DirectGUI item manager; game decisions remain in rules modules."""

from direct.gui.DirectGui import DirectButton, DirectLabel
from direct.showbase.DirectObject import DirectObject
from direct.showbase.MessengerGlobal import messenger
from model.inventory import Inventory
from model.item import EquipmentSlot, Item, ItemType
from rules import commerce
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

    def __init__(self, base, ui, characters, available_items=None, done_event="main_menu_requested", party=None, shop=None):
        """Use a mutable iterable with remove() for finite available items.

        When available_items is None, the unlimited test shop remains available.
        """
        super().__init__()
        self.base_window, self.ui = base, ui
        self.available_items = available_items
        self.party = party
        self.shop = shop
        self.done_event = done_event
        self.characters = list(characters)
        self.selected_index = 0
        self.selected_character = self.characters[0] if self.characters else None
        self.transfer_selection = None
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
        if self.party is not None:
            pool_label = "Pool gold and items" if self.shop is None and self.available_items is not None else "Pool gold"
            for label, command in ((pool_label, self.handle_pool), ("Share gold", self.handle_share)):
                self.buttons.addItem(DirectButton(
                    parent=self.buttons, text=label, scale=self.ui.SMALL,
                    text_font=self.ui.label_font, command=command,
                ))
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
        for index, character in enumerate(self.characters):
            DirectButton(
                parent=self.content,
                text=character.name or f"Character {index + 1}",
                scale=self.ui.SMALL,
                text_font=self.ui.label_font,
                command=self.select_character_index,
                extraArgs=[index],
                pos=(-0.95 + (index % 4) * 0.62, 0, 0.66 - (index // 4) * 0.07),
            )
        if self.transfer_selection is not None:
            self.status["text"] = f"Give {self.transfer_selection.name} to whom?"
            for index, character in enumerate(c for c in self.characters if c is not char):
                DirectButton(
                    parent=self.content,
                    text=f"Give to {character.name or 'Unnamed'}",
                    scale=self.ui.SMALL,
                    text_font=self.ui.label_font,
                    command=self.confirm_transfer,
                    extraArgs=[character],
                    pos=(-0.6 + (index % 3) * 0.6, 0, 0.30 - (index // 3) * 0.08),
                )
            DirectButton(
                parent=self.content, text="Cancel give", scale=self.ui.SMALL,
                text_font=self.ui.label_font, command=self.cancel_transfer,
                pos=(-0.6, 0, -0.15),
            )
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
            f"Gold: {char.gold}" + (f"  Party pool: {self.party.pooled_gold}" if self.party is not None else ""),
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
            if self.shop is not None:
                self._button("Sell", self.handle_sell, item).setPos(0.85, 0, y)
                if self.shop.definition.appraisal_fee is not None:
                    self._button("Appraise", self.handle_appraise, item).setPos(1.05, 0, y)
        DirectLabel(
            parent=self.content,
            text="SHOP" if self.shop is not None else ("TEST SHOP" if self.available_items is None else "AVAILABLE ITEMS"),
            text_font=self.ui.label_font,
            text_scale=0.04,
            pos=(-1.08, 0, -0.40),
            frameColor=(0, 0, 0, 0),
        )
        items = self.shop.definition.stock if self.shop is not None else (self.SHOP_ITEMS if self.available_items is None else self.available_items)
        for index, item in enumerate(items):
            label = f"Buy {item.name} ({item.gold_value * item.quantity} gp)" if self.shop is not None else f"Take {item.name}"
            self._button(label, self.handle_buy if self.shop is not None else self.handle_shop, index if self.shop is not None else item).setPos(
                -0.72 + (index % 3) * 0.55, 0, -0.50 - (index // 3) * 0.065
            )

    def select_character(self, step):
        self.select_character_index((self.selected_index + step) % len(self.characters))

    def select_character_index(self, index):
        self.transfer_selection = None
        self.selected_index = index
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

    def handle_pool(self):
        try:
            if self.shop is not None:
                commerce.pool_shop_gold(self.party, self.selected_character)
            else:
                if isinstance(self.available_items, Inventory):
                    if any(self.available_items is member.inventory for member in self.party.members):
                        raise ValueError("treasure inventory cannot be a party member's inventory")
                    trial = Inventory()
                    for item in self.available_items:
                        trial.add(item, in_hands=getattr(item, "is_large_container", False))
                    trial.owner = self.available_items.owner
                    for member in self.party.members:
                        equipped = member.inventory.equipped.values()
                        for item in member.inventory:
                            if item not in equipped:
                                trial.add(item, in_hands=getattr(item, "is_large_container", False))
                commerce.pool_gold(self.party)
                if self.available_items is not None:
                    start = len(self.party.pooled_items)
                    commerce.pool_items(self.party)
                    for item in self.party.pooled_items[start:]:
                        if isinstance(self.available_items, Inventory):
                            self.available_items.add(item, in_hands=getattr(item, "is_large_container", False))
                        else:
                            self.available_items.append(item)
                    del self.party.pooled_items[start:]
            self.transfer_selection = None
            self.refresh()
        except ValueError as exc:
            self._message(str(exc))

    def handle_share(self):
        try:
            if not self.party.members:
                raise ValueError("cannot share gold with an empty party")
            commerce.pool_gold(self.party)
            commerce.share_gold(self.party)
            self.refresh()
        except ValueError as exc:
            self._message(str(exc))

    def handle_buy(self, stock_index):
        try:
            commerce.buy(self.shop, self.selected_character, stock_index)
            self.refresh()
        except ValueError as exc:
            self._message(str(exc))

    def handle_sell(self, item):
        try:
            commerce.sell(self.shop, self.selected_character, item)
            self.refresh()
        except ValueError as exc:
            self._message(str(exc))

    def handle_appraise(self, item):
        try:
            value = commerce.appraise(self.shop, self.selected_character, item)
            self.refresh()
            self._message(f"{item.name}: {value} gp")
        except ValueError as exc:
            self._message(str(exc))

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
        if len(self.characters) > 1 and item in self.selected_character.inventory.items:
            self.transfer_selection = item
            self.refresh()

    def cancel_transfer(self):
        self.transfer_selection = None
        self.refresh()

    def confirm_transfer(self, target):
        item = self.transfer_selection
        if item is None or target is self.selected_character or target not in self.characters:
            return
        try:
            transfer_item(self.selected_character, target, item)
            self.transfer_selection = None
            self.refresh()
        except (ValueError, EquipmentError) as exc:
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
            self.selected_character.inventory.add(item, in_hands=getattr(item, "is_large_container", False))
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
