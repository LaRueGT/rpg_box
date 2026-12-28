from direct.showbase.DirectObject import DirectObject
from direct.showbase.MessengerGlobal import messenger
from rules.party_rules import PartyRules

from ui.layout import LayoutLoader, ui_layout_values


class PartyAssign(DirectObject):
    def __init__(
        self, base, ui, character_list, party_obj
    ):
        super().__init__()
        self.base_window = base
        self.ui = ui
        self.party_rules = PartyRules(character_list, party_obj)
        self.check_buttons = {}
        values = ui_layout_values(ui)
        values["character_rows"] = max(1, (len(character_list) + 2) // 3)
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
        for i, char in enumerate(self.party_rules.available_characters):
            is_in_party = self.party_rules.is_selected(char)
            instance_name = f"character_{i}"
            self.widgets.update(
                self.layout.instantiate_template(
                    "character_checkbox", instance_name,
                    values={
                        "character_name": char.name,
                        "is_selected": is_in_party,
                        "callback_args": [char],
                        "row": i // 3,
                        "column": i % 3,
                    },
                )
            )
            cb = self.widgets[f"{instance_name}.check_button"]
            self.check_buttons[char] = cb

    def handle_check(self, status, char):
        accepted = self.party_rules.set_selected(char, status)
        if not accepted:
            self.check_buttons[char]['indicatorValue'] = False

    def handle_back(self):
        self.party_rules.apply_to_party()
        messenger.send("main_menu_requested")
