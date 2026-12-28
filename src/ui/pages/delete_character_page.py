from direct.showbase.DirectObject import DirectObject
from direct.showbase.MessengerGlobal import messenger

from ui.layout import LayoutLoader, ui_layout_values


class DeleteCharacter(DirectObject):
    """Page for selecting and deleting characters outside the active party."""

    def __init__(self, base, ui, character_list, party_obj):
        super().__init__()
        self.base_window = base
        self.ui = ui
        self.available_characters = [
            character for character in character_list
            if character not in party_obj.members
        ]
        self.selected_characters = set()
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
                        "callback_args": [character],
                        "row": index // 3,
                        "column": index % 3,
                    },
                )
            )
            check_button = self.widgets[f"{instance_name}.check_button"]
            self.check_buttons[character] = check_button

    def handle_check(self, status, character):
        if status:
            self.selected_characters.add(character)
        else:
            self.selected_characters.discard(character)

    def handle_delete(self):
        messenger.send(
            "delete_characters_requested",
            [list(self.selected_characters)],
        )

    def handle_back(self):
        messenger.send("main_menu_requested")
