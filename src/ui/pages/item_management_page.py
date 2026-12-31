"""DirectGUI item manager; the server decides every item action."""

from direct.showbase.DirectObject import DirectObject
from direct.showbase.MessengerGlobal import messenger

from protocol import requests
from protocol.views import InventoryMode
from ui.gui import asset_path
from ui.layout import LayoutLoader, ui_layout_values


HEADINGS = {
    InventoryMode.SHOP: "SHOP",
    InventoryMode.TEST_SHOP: "TEST SHOP",
    InventoryMode.TREASURE: "AVAILABLE ITEMS",
}


class ItemManagement(DirectObject):
    def __init__(self, base, ui, client, done_event="main_menu_requested"):
        super().__init__()
        self.base_window, self.ui, self.client = base, ui, client
        self.done_event = done_event
        self.inventory = client.state.inventory
        self.characters = list(self.inventory.characters)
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
        inventory = self.inventory = self.client.state.inventory
        self.characters = list(inventory.characters)
        self.selected_index = min(self.selected_index, max(0, len(self.characters) - 1))
        self.selected_character = (
            self.characters[self.selected_index] if self.characters else None
        )
        shopping = inventory.mode is InventoryMode.SHOP
        looting = inventory.mode is InventoryMode.TREASURE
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
            "action_button",
            "back",
            {
                "button_text": "Leave remaining" if looting else "[B] Back",
                "button_command": self.handle_back,
                "button_args": [],
                "action_bar_parent": self.buttons,
            },
        )
        if inventory.pooled_gold is not None:
            pool_label = "Pool gold and items" if looting else "Pool gold"
            for index, (label, command) in enumerate(
                ((pool_label, self.handle_pool), ("Share gold", self.handle_share))
            ):
                self._add_template(
                    "action_button", f"party_action_{index}",
                    {
                        "button_text": label,
                        "button_command": command,
                        "button_args": [],
                        "action_bar_parent": self.buttons,
                    },
                )
        if len(self.characters) > 1:
            for index, (text, step) in enumerate(
                (("Previous character", -1), ("Next character", 1))
            ):
                self._add_template(
                    "action_button", f"character_navigation_{index}",
                    {
                        "button_text": text,
                        "button_command": self.select_character,
                        "button_args": [step],
                        "action_bar_parent": self.buttons,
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
        self.transfer_selection = self._carried(self.transfer_selection)
        if self.transfer_selection is not None:
            self.status["text"] = f"Give {self.transfer_selection.name} to whom?"
            for index, character in enumerate(c for c in self.characters if c is not char):
                self._add_template(
                    "content_button", f"transfer_target_{index}",
                    {
                        "button_text": f"Give to {character.name or 'Unnamed'}",
                        "button_command": self.confirm_transfer,
                        "button_args": [character.id],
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
            f"{i.name[:27]:<27} {i.location}" for i in char.items
        ]
        lines += [
            "",
            f"Encumbrance: {char.encumbrance}/{char.carrying_capacity} coins",
            f"Movement: {char.movement_rate}",
            f"Gold: {char.gold}" + (f"  Party pool: {inventory.pooled_gold}" if inventory.pooled_gold is not None else ""),
        ]
        self.status["text"] = "\n".join(lines)
        for index, item in enumerate(char.items):
            y = 0.32 - index * 0.075
            self._button(f"Equip {item.name}", self.handle_equip, item.id, (-0.62, 0, y))
            self._button("Drop", self.handle_drop, item.id, (0.35, 0, y))
            if len(self.characters) > 1:
                self._button("Give", self.handle_transfer, item.id, (0.62, 0, y))
            if shopping:
                self._button("Sell", self.handle_sell, item.id, (0.85, 0, y))
                if inventory.can_appraise:
                    self._button("Appraise", self.handle_appraise, item.id, (1.05, 0, y))
        if inventory.mode is InventoryMode.MANAGE:
            return
        self._add_template(
            "section_heading", "available_items_heading",
            {
                "heading_text": HEADINGS[inventory.mode],
                "heading_pos": (-1.08, 0, -0.40),
            },
        )
        for index, item in enumerate(inventory.available):
            label = f"Buy {item.name} ({item.price} gp)" if shopping else f"Take {item.name}"
            self._button(
                label,
                self.handle_buy if shopping else self.handle_take,
                item.id,
                (-0.72 + (index % 3) * 0.55, 0, -0.50 - (index // 3) * 0.065),
            )

    def select_character(self, step):
        self.select_character_index((self.selected_index + step) % len(self.characters))

    def select_character_index(self, index):
        self.transfer_selection = None
        self.selected_index = index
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

    def _carried(self, item):
        """Return the current view of a carried item, if it is still carried."""
        if item is None:
            return None
        return next((i for i in self.selected_character.items if i.id == item.id), None)

    def _send(self, request):
        """Send an action, then redraw or show why it was refused."""
        response = self.client.send(request)
        if response.accepted:
            self.transfer_selection = None
            self.refresh()
        else:
            self._message(response.error)
        return response

    def _act(self, kind, item_id):
        if self.selected_character is None:
            return None
        return self._send(kind(self.selected_character.id, item_id))

    def handle_pool(self):
        selected = self.selected_character
        self._send(requests.PoolParty(selected.id if selected is not None else None))

    def handle_share(self):
        self._send(requests.ShareGold())

    def handle_buy(self, item_id):
        self._act(requests.BuyItem, item_id)

    def handle_sell(self, item_id):
        self._act(requests.SellItem, item_id)

    def handle_appraise(self, item_id):
        if self.selected_character is None:
            return
        item = next((i for i in self.selected_character.items if i.id == item_id), None)
        response = self._act(requests.AppraiseItem, item_id)
        if response.accepted and item is not None:
            self._message(f"{item.name}: {response.outcome.appraised_value} gp")

    def handle_equip(self, item_id):
        self._act(requests.EquipItem, item_id)

    def handle_drop(self, item_id):
        self._act(requests.DropItem, item_id)

    def handle_take(self, item_id):
        self._act(requests.TakeItem, item_id)

    def handle_transfer(self, item_id):
        if len(self.characters) > 1:
            item = next((i for i in self.selected_character.items if i.id == item_id), None)
            if item is not None:
                self.transfer_selection = item
                self.refresh()

    def cancel_transfer(self):
        self.transfer_selection = None
        self.refresh()

    def confirm_transfer(self, recipient_id):
        item = self.transfer_selection
        if item is None:
            return
        self._send(requests.GiveItem(self.selected_character.id, item.id, recipient_id))

    def handle_back(self):
        self.ignore("escape")
        messenger.send(self.done_event)
