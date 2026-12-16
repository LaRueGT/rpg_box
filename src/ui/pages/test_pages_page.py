from direct.gui.DirectGui import DirectButton, DirectLabel
from direct.showbase.DirectObject import DirectObject
from direct.showbase.MessengerGlobal import messenger


class TestPagesPage(DirectObject):
    PAGE_OPTIONS = (
        ("Intro Slideshow", "Intro"),
        ("Cover Menu", "Cover"),
        ("Narrative Demo", "Demo"),
        ("Main Menu", "Main"),
        ("Character Creation - Page 1", "Chargen"),
        ("Character Creation - Page 2", "ChargenP2"),
        ("Character Sheet", "CharacterSheet"),
        ("Party Assignment", "Party"),
        ("Delete Character", "DeleteCharacter"),
        ("Item Management", "ItemManagement"),
        ("Matte Scene", "MatteMenu"),
        ("Exploration", "Exploration"),
    )

    def __init__(self, base, ui):
        super().__init__()
        self.base_window = base
        self.ui = ui
        self.page_frame = ui.make_content_frame(
            frame_color=ui.PANEL,
            frame_size=(-1.08, 1.08, -.78, .78),
        )
        DirectLabel(
            parent=self.page_frame,
            text="TEST PAGES",
            text_font=ui.label_font,
            text_scale=ui.TITLE,
            text_fg=ui.GOLD,
            pos=(0, 0, .63),
            frameColor=(0, 0, 0, 0),
        )
        for index, (label, state) in enumerate(self.PAGE_OPTIONS):
            column = index % 2
            row = index // 2
            DirectButton(
                parent=self.page_frame,
                text=label,
                text_font=ui.label_font,
                scale=ui.SMALL,
                pos=(-.53 if column == 0 else .53, 0, .38 - row * .12),
                command=self.select_page,
                extraArgs=[state],
            )
        DirectButton(
            parent=self.page_frame,
            text="[B] Back to Main Menu",
            text_font=ui.label_font,
            scale=ui.SMALL,
            pos=(0, 0, -.49),
            command=self.handle_back,
        )
        DirectLabel(
            parent=self.page_frame,
            text="Press F10 from any page to return here.",
            text_font=ui.label_font,
            text_scale=ui.SMALL,
            text_fg=ui.PAPER,
            pos=(0, 0, -.66),
            frameColor=(0, 0, 0, 0),
        )

    def select_page(self, state):
        if state in {value for _, value in self.PAGE_OPTIONS}:
            messenger.send("test_page_selected", [state])

    def handle_back(self):
        messenger.send("test_pages_back")

    def destroy(self):
        self.ignoreAll()