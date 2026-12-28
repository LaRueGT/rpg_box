"""DirectGUI item manager; game decisions remain in rules modules."""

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
from ui.gui import asset_path
from ui.layout import LayoutLoader, ui_layout_values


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
        self.layout_loader = LayoutLoader(
            self,
            ui,
            values={
                **ui_layout_values(ui),
                "paper_texture": str(asset_path("ui/graph_sheet_item_management.png")),
            },
        )
        self.widgets = self.layout_loader.load("item_management.xml")
        self.page_frame = self.widgets["page_frame"]
        self.content = self.widgets["content"]
        self.status = self.widgets["status"]
        self.buttons = self.widgets["buttons"]
        self._template_instances = []
        self._refresh_number = 0
        self.accept("escape", self.handle_back)

    def display(self):
        self.refresh()

    def refresh(self):
        # Refreshing the inventory must not append another copy of the Back
        # button to the persistent bottom bar.
        self.buttons.clear_items()
        for instance_name in self._template_instances:
            self.layout_loader.forget_instance(instance_name)
        self._template_instances.clear()
        for child in list(self.content.getChildren()):
            if child != self.status:
                child.removeNode()
        self._refresh_number += 1
        self._add_template(
            "row_button",
            "back",
            {
                "button_text": "[B] Back" if self.available_items is None else "Leave remaining",
                "button_scale": self.ui.BUTTON if self.available_items is None else self.ui.SMALL,
                "button_command": self.handle_back,
                "button_args": [],
            },
        )
        if self.party is not None:
            pool_label = "Pool gold and items" if self.shop is None and self.available_items is not None else "Pool gold"
            for index, (label, command) in enumerate(
                ((pool_label, self.handle_pool), ("Share gold", self.handle_share))
            ):
                self._add_template(
                    "row_button", f"party_action_{index}",
                    {
                        "button_text": label,
                        "button_scale": self.ui.SMALL,
                        "button_command": command,
                        "button_args": [],
                    },
                )
        if len(self.characters) > 1:
            for index, (text, step) in enumerate(
                (("Previous character", -1), ("Next character", 1))
            ):
                self._add_template(
                    "row_button", f"character_navigation_{index}",
                    {
                        "button_text": text,
                        "button_scale": self.ui.SMALL,
                        "button_command": self.select_character,
                        "button_args": [step],
                    },
                )
        char = self.selected_character
        if char is None:
            self.status["text"] = "No characters available."
            return
        for index, character in enumerate(self.characters):
            self._add_template(
                "content_button", f"character_{index}",
                {
                    "button_text": character.name or f"Character {index + 1}",
                    "button_command": self.select_character_index,
                    "button_args": [index],
                    "button_pos": (-0.95 + (index % 4) * 0.62, 0, 0.66 - (index // 4) * 0.07),
                    "button_frame_size": None,
                },
            )
        if self.transfer_selection is not None:
            self.status["text"] = f"Give {self.transfer_selection.name} to whom?"
            for index, character in enumerate(c for c in self.characters if c is not char):
                self._add_template(
                    "content_button", f"transfer_target_{index}",
                    {
                        "button_text": f"Give to {character.name or 'Unnamed'}",
                        "button_command": self.confirm_transfer,
                        "button_args": [character],
                        "button_pos": (-0.6 + (index % 3) * 0.6, 0, 0.30 - (index // 3) * 0.08),
                        "button_frame_size": None,
                    },
                )
            self._add_template(
                "content_button", "cancel_transfer",
                {
                    "button_text": "Cancel give",
                    "button_command": self.cancel_transfer,
                    "button_args": [],
                    "button_pos": (-0.6, 0, -0.15),
                    "button_frame_size": None,
                },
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
            self._button(f"Equip {item.name}", self.handle_equip, item, (-0.62, 0, y))
            self._button("Drop", self.handle_drop, item, (0.35, 0, y))
            if len(self.characters) > 1:
                self._button("Give", self.handle_transfer, item, (0.62, 0, y))
            if self.shop is not None:
                self._button("Sell", self.handle_sell, item, (0.85, 0, y))
                if self.shop.definition.appraisal_fee is not None:
                    self._button("Appraise", self.handle_appraise, item, (1.05, 0, y))
        self._add_template(
            "section_heading", "available_items_heading",
            {
                "heading_text": "SHOP" if self.shop is not None else (
                    "TEST SHOP" if self.available_items is None else "AVAILABLE ITEMS"
                ),
                "heading_pos": (-1.08, 0, -0.40),
            },
        )
        items = self.shop.definition.stock if self.shop is not None else (self.SHOP_ITEMS if self.available_items is None else self.available_items)
        for index, item in enumerate(items):
            label = f"Buy {item.name} ({item.gold_value * item.quantity} gp)" if self.shop is not None else f"Take {item.name}"
            self._button(
                label,
                self.handle_buy if self.shop is not None else self.handle_shop,
                index if self.shop is not None else item,
                (-0.72 + (index % 3) * 0.55, 0, -0.50 - (index // 3) * 0.065),
            )

    def select_character(self, step):
        self.select_character_index((self.selected_index + step) % len(self.characters))

    def select_character_index(self, index):
        self.transfer_selection = None
        self.selected_index = index
        self.selected_character = self.characters[self.selected_index]
        self.refresh()

    def _button(self, text, command, item, pos):
        return self._add_template(
            "content_action_button", f"action_{len(self._template_instances)}",
            {
                "button_text": f"[{text[0]}] {text[1:]}",
                "button_command": command,
                "button_args": [item],
                "button_pos": pos,
            },
        )

    def _add_template(self, template_name, name, values):
        instance_name = f"refresh_{self._refresh_number}.{name}"
        self._template_instances.append(instance_name)
        widgets = self.layout_loader.instantiate_template(template_name, instance_name, values=values)
        return next(iter(widgets.values()))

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
