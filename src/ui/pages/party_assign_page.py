from direct.showbase.DirectObject import DirectObject
from direct.showbase.MessengerGlobal import messenger

from protocol.requests import AssignParty

from ui.layout import LayoutLoader, ui_layout_values


class PartyAssign(DirectObject):
    def __init__(self, base, ui, client):
        super().__init__()
        self.base_window = base
        self.ui = ui
        self.client = client
        state = client.state
        self.characters = state.roster
        self.max_party_size = state.max_party_size
        in_party = {member.id for member in state.party}
        # The selection stays local until leaving the page submits it.
        self.selected_ids = {
            char.id for char in self.characters if char.id in in_party
        }
        for char_id in self._ordered_selection()[self.max_party_size:]:
            self.selected_ids.discard(char_id)
        self.check_buttons = {}
        values = ui_layout_values(ui)
        values["character_rows"] = max(1, (len(self.characters) + 2) // 3)
        self.layout = LayoutLoader(
            self, ui, values=values,
            handlers={
                "handle_check": self.handle_check,
                "handle_back": self.handle_back,
            },
        )
        self.widgets = self.layout.load("party_assign.xml")
        self.cover_label_frame = self.widgets["cover_label_frame"]
        self.label = self.widgets["label"]
        self.list_frame = self.widgets["list_frame"]
        self.button_frame = self.widgets["button_frame"]

    def display_party_assign(self):
        # Clear previous frame if necessary
        for i, char in enumerate(self.characters):
            is_in_party = self.is_selected(char.id)
            instance_name = f"character_{i}"
            self.widgets.update(
                self.layout.instantiate_template(
                    "character_checkbox", instance_name,
                    values={
                        "character_name": char.name,
                        "is_selected": is_in_party,
                        "callback_args": [char.id],
                        "row": i // 3,
                        "column": i % 3,
                    },
                )
            )
            cb = self.widgets[f"{instance_name}.check_button"]
            self.check_buttons[char.id] = cb

    def _ordered_selection(self):
        return tuple(char.id for char in self.characters if char.id in self.selected_ids)

    def is_selected(self, char_id):
        return char_id in self.selected_ids

    def handle_check(self, status, char_id):
        if not status:
            self.selected_ids.discard(char_id)
        elif self.is_selected(char_id) or len(self.selected_ids) < self.max_party_size:
            self.selected_ids.add(char_id)
        else:
            self.check_buttons[char_id]['indicatorValue'] = False

    def handle_back(self):
        response = self.client.send(AssignParty(self._ordered_selection()))
        if response.accepted:
            messenger.send("main_menu_requested")
        else:
            self.label["text"] = response.error
