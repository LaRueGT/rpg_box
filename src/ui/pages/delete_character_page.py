from direct.showbase.DirectObject import DirectObject
from direct.showbase.MessengerGlobal import messenger

from protocol.requests import DeleteCharacters
from ui.layout import LayoutLoader, ui_layout_values


class DeleteCharacter(DirectObject):
    """Page for selecting and deleting characters outside the active party."""

    def __init__(self, base, ui, client):
        super().__init__()
        self.base_window = base
        self.ui = ui
        self.client = client
        in_party = {member.id for member in client.state.party}
        self.available_characters = [
            character for character in client.state.roster
            if character.id not in in_party
        ]
        self.selected_ids = set()
        self.check_buttons = {}
        values = ui_layout_values(ui)
        values["character_rows"] = max(1, (len(self.available_characters) + 2) // 3)
        self.layout = LayoutLoader(
            self, ui, values=values,
            handlers={
                "handle_check": self.handle_check,
                "handle_delete": self.handle_delete,
                "handle_back": self.handle_back,
            },
        )
        self.widgets = self.layout.load("delete_character.xml")
        self.page_frame = self.widgets["page_frame"]
        self.label = self.widgets["label"]
        self.list_frame = self.widgets["list_frame"]
        self.button_frame = self.widgets["button_frame"]

    def display_delete_characters(self):
        for index, character in enumerate(self.available_characters):
            instance_name = f"character_{index}"
            self.widgets.update(
                self.layout.instantiate_template(
                    "character_checkbox", instance_name,
                    values={
                        "character_name": character.name,
                        "callback_args": [character.id],
                        "row": index // 3,
                        "column": index % 3,
                    },
                )
            )
            check_button = self.widgets[f"{instance_name}.check_button"]
            self.check_buttons[character.id] = check_button

    def handle_check(self, status, character_id):
        if status:
            self.selected_ids.add(character_id)
        else:
            self.selected_ids.discard(character_id)

    def handle_delete(self):
        chosen = tuple(
            character.id for character in self.available_characters
            if character.id in self.selected_ids
        )
        response = self.client.send(DeleteCharacters(chosen))
        if response.accepted:
            messenger.send("main_menu_requested")
        else:
            self.label["text"] = response.error

    def handle_back(self):
        messenger.send("main_menu_requested")
