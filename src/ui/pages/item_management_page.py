"""DirectGUI item manager; the server decides every item action."""

from pathlib import Path

from direct.showbase.DirectObject import DirectObject
from direct.showbase.MessengerGlobal import messenger
from panda3d.core import Filename

from protocol import requests
from protocol.views import InventoryMode
from tools.generate_open_chest import ensure_open_chest
from ui.layout import LayoutLoader, ui_layout_values
from ui.pages.paper_page import PaperPage


HEADINGS = {
    InventoryMode.SHOP: "SHOP",
    InventoryMode.TEST_SHOP: "TEST SHOP",
    InventoryMode.TREASURE: "AVAILABLE ITEMS",
}

ITEM_X = -0.92
LOCATION_X = -0.28
ROW_STEP = 0.064


class ItemManagement(PaperPage, DirectObject):
    def __init__(self, base, ui, client, done_event="main_menu_requested"):
        super().__init__()
        self.base_window, self.ui, self.client = base, ui, client
        self.done_event = done_event
        self.inventory = client.state.inventory
        self.characters = list(self.inventory.characters)
        self.selected_index = 0
        self.selected_character = self.characters[0] if self.characters else None
        self.transfer_selection = None
        chest_path = Path(ensure_open_chest())
        layout_values = ui_layout_values(ui)
        layout_values.update(self.paper_layout_values(ui))
        layout_values.update({
            "base_window": base,
            "chest_texture": str(Filename.fromOsSpecific(str(chest_path))),
        })
        self.layout_loader = LayoutLoader(
            self,
            ui,
            values=layout_values,
        )
        self.widgets = self.layout_loader.load("item_management.xml")
        self.page_frame = self.widgets["page_frame"]
        self.content = self.widgets["content"]
        self.setup_paper_chrome(self.page_frame, selectable=True)
        self.title = self.widgets["title"]
        self.item_heading = self.widgets["item_heading"]
        self.location_heading = self.widgets["location_heading"]
        self.stats = self.widgets["stats"]
        self.status = self.widgets["status"]
        self.buttons = self.widgets["buttons"]
        self._persistent = (
            self.title, self.item_heading, self.location_heading, self.stats, self.status,
        )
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
            if child not in self._persistent:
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
        char = self.selected_character
        self._sync_party_selection()
        if char is None:
            self._clear_listing()
            self.status["text"] = "No characters available."
            return
        list_top = 0.26
        self.transfer_selection = self._carried(self.transfer_selection)
        if self.transfer_selection is not None:
            self.title["text"] = f"{char.name or 'Unnamed'}  ITEM MANAGEMENT"
            self.item_heading["text"] = ""
            self.location_heading["text"] = ""
            self.stats["text"] = ""
            self.status["text"] = f"Give {self.transfer_selection.name} to whom?"
            for index, character in enumerate(c for c in self.characters if c is not char):
                self._add_template(
                    "content_button", f"transfer_target_{index}",
                    {
                        "button_text": f"Give to {character.name or 'Unnamed'}",
                        "button_command": self.confirm_transfer,
                        "button_args": [character.id],
                        "button_pos": (
                            -0.55 + (index % 3) * 0.55,
                            0,
                            list_top - (index // 3) * 0.10,
                        ),
                        "button_frame_size": (-5.2, 5.2, -0.75, 0.8),
                    },
                )
            self._add_template(
                "content_button", "cancel_transfer",
                {
                    "button_text": "Cancel give",
                    "button_command": self.cancel_transfer,
                    "button_args": [],
                    "button_pos": (-0.55, 0, list_top - 0.22),
                    "button_frame_size": (-5.2, 5.2, -0.75, 0.8),
                },
            )
            return
        self.title["text"] = f"{char.name or 'Unnamed'}  ITEM MANAGEMENT"
        self.item_heading["text"] = "Item"
        self.location_heading["text"] = "Location"
        self.item_heading.setZ(list_top)
        self.location_heading.setZ(list_top)
        for index, item in enumerate(char.items):
            y = list_top - 0.08 - index * ROW_STEP
            self._label(f"item_{index}", item.name, (ITEM_X, 0, y))
            self._label(f"location_{index}", item.location, (LOCATION_X, 0, y))
            actions = [("Equip", self.handle_equip), ("Drop", self.handle_drop)]
            if len(self.characters) > 1:
                actions.append(("Give", self.handle_transfer))
            if shopping:
                actions.append(("Sell", self.handle_sell))
                if inventory.can_appraise:
                    actions.append(("Appraise", self.handle_appraise))
            start_x = 0.34 if len(actions) > 3 else 0.42
            step = 0.175 if len(actions) > 3 else 0.23
            for action_index, (label, command) in enumerate(actions):
                self._button(label, command, item.id, (start_x + action_index * step, 0, y))
        stats_y = list_top - 0.10 - max(len(char.items), 1) * ROW_STEP
        pool = (
            f"  Party pool: {inventory.pooled_gold}"
            if inventory.pooled_gold is not None else ""
        )
        self.stats["text"] = (
            f"Encumbrance: {char.encumbrance}/{char.carrying_capacity} coins"
            f"    Movement: {char.movement_rate}    Gold: {char.gold}{pool}"
        )
        self.stats.setZ(stats_y)
        self.status["text"] = ""
        if inventory.mode is InventoryMode.MANAGE:
            return
        heading_y = stats_y - 0.10
        self._add_template(
            "section_heading", "available_items_heading",
            {
                "heading_text": HEADINGS[inventory.mode],
                "heading_pos": (-0.92, 0, heading_y),
            },
        )
        for index, item in enumerate(inventory.available):
            label = f"Buy {item.name} ({item.price} gp)" if shopping else f"Take {item.name}"
            self._button(
                label,
                self.handle_buy if shopping else self.handle_take,
                item.id,
                (-0.62 + (index % 3) * 0.62, 0, heading_y - 0.09 - (index // 3) * 0.072),
            )

    def paper_party_members(self):
        party = list(getattr(self.client.state, "party", ()) or ())
        if party:
            return party
        roster = {
            member.id: member
            for member in getattr(self.client.state, "roster", ()) or ()
        }
        members = []
        for character in self.characters:
            members.append(roster.get(character.id, character))
        return members

    def _sync_party_selection(self):
        members = self.paper_party_members()
        if self.selected_character is not None:
            for index, member in enumerate(members):
                if getattr(member, "id", None) == self.selected_character.id:
                    self.selected_member_index = index
                    break
        self._refresh_party_panel()

    def on_paper_party_selected(self, index):
        members = self.paper_party_members()
        if not members or not self.characters:
            return
        member_id = getattr(members[index], "id", None)
        for character_index, character in enumerate(self.characters):
            if character.id == member_id:
                self.select_character_index(character_index)
                return
        if index < len(self.characters):
            self.select_character_index(index)

    def select_character(self, step):
        self.select_character_index((self.selected_index + step) % len(self.characters))

    def select_character_index(self, index):
        self.transfer_selection = None
        self.selected_index = index
        self.selected_member_index = index
        self.refresh()

    def _clear_listing(self):
        self.title["text"] = "ITEM MANAGEMENT"
        self.item_heading["text"] = ""
        self.location_heading["text"] = ""
        self.stats["text"] = ""

    def _label(self, name, text, pos):
        return self._add_template(
            "content_label", name,
            {"label_text": text, "label_pos": pos},
        )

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

    def destroy(self):
        self.ignoreAll()
        self.destroy_paper_chrome()
