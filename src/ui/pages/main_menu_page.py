import sys
from direct.showbase.MessengerGlobal import messenger
from direct.showbase.DirectObject import DirectObject
from model import party

from ui.layout import LayoutLoader, ui_layout_values


class MainMenu(DirectObject):
    def __init__(self, base, ui, character_list=None, enable_test_pages=False):
        super().__init__()
        # setup
        self.base_window = base
        self.ui = ui
        self.enable_test_pages = enable_test_pages
        self.layout = LayoutLoader(
            self, ui, values=ui_layout_values(ui),
            handlers={
                "handle_create_button": self.handle_create_button,
                "handle_delete_button": self.handle_delete_button,
                "handle_modify_button": self.handle_modify_button,
                "handle_view_button": self.handle_view_button,
                "handle_play_button": self.handle_play_button,
                "handle_assign_party_button": self.handle_assign_party_button,
                "handle_load_button": self.handle_load_button,
                "handle_save_button": self.handle_save_button,
                "handle_quit_button": self.handle_quit_button,
                "handle_test_pages_button": self.handle_test_pages_button,
            },
        )
        self.widgets = self.layout.load("main_menu.xml")
        self.text_frame = self.widgets["text_frame"]
        self.cover_label = self.widgets["cover_label"]
        self.button_frame = self.widgets["button_frame"]
        self.party: party.Party = party.Party()
        self.recruitable_characters = character_list if character_list is not None else []
        self.test_pages_button = None
        self.accept('q', self.handle_quit_button)
        self.accept('escape', self.handle_quit_button)
        if self.enable_test_pages:
            self.accept('x', self.handle_test_pages_button)

    # button handlers
    def handle_quit_button(self):
        self.ignore('q')
        sys.exit(0)

    def handle_create_button(self):
        print("create button pressed")
        messenger.send("chargen_button_pressed")

    def handle_delete_button(self):
        print("delete button pressed")
        messenger.send("delete_character_button_pressed")

    def handle_modify_button(self):
        print("modify button pressed")

    def handle_view_button(self):
        print("view button pressed")
        messenger.send("view_character_button_pressed")

    def handle_play_button(self):
        print("play button pressed")
        if self.party.members:
            messenger.send("begin_adventuring_button_pressed")
        else:
            self.cover_label["text"] = "Party Members\n\nAssign at least one character before beginning an adventure."

    def handle_assign_party_button(self):
        print("assign party button pressed")
        messenger.send("party_assign_button_pressed")

    def handle_load_button(self):
        print("load button pressed")

    def handle_save_button(self):
        print("save button pressed")

    def handle_test_pages_button(self):
        if self.enable_test_pages:
            messenger.send("test_pages_requested")


    def display_main_menu(self):
        self.update_party_display()
        if self.enable_test_pages:
            self.widgets.update(
                self.layout.instantiate_template(
                    "test_pages_button", "test_pages",
                )
            )
            self.test_pages_button = self.widgets["test_pages.test_pages_button"]

    def update_party_display(self):
        """Refresh the party summary shown in the main-menu content frame."""
        heading = "{:<24}{:>4}{:>8}".format("Name", "AC", "HP")
        members = "\n".join(
            "{:<24}{:>4}{:>8}".format(
                member.name,
                self._armor_class(member),
                member.current_hp,
            )
            for member in self.party.members
        )
        party_text = "Party Members\n\n" + heading
        self.cover_label['text'] = party_text + ("\n" + members if members else "\n(None selected)")

    @staticmethod
    def _armor_class(character):
        try:
            return character.armor_class
        except (AttributeError, TypeError, ValueError):
            return "-"
