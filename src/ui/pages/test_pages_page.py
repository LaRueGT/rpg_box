from pathlib import Path

from direct.gui.DirectGui import DirectButton, DirectLabel
from direct.showbase.DirectObject import DirectObject
from direct.showbase.MessengerGlobal import messenger
from panda3d.core import TexturePool

from tools.generate_drawings import ensure_drawings
from tools.generate_paper import ensure_paper
from tools.generate_sounds import generate_sounds
from tools.generate_textures import ensure_exit_doorway, ensure_textures


ASSETS_DIR = Path(__file__).resolve().parents[3] / "assets"


def clear_generated_images(directory, patterns):
    for pattern in patterns:
        for path in directory.glob(pattern):
            path.unlink()
    TexturePool.releaseAllTextures()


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
        ("Combat", "Combat"),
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
                pos=(-.53 if column == 0 else .53, 0, .36 - row * .105),
                command=self.select_page,
                extraArgs=[state],
            )
        for index, (label, command) in enumerate((
            ("Regenerate Sounds", self.regenerate_sounds),
            ("Regenerate Textures", self.regenerate_textures),
            ("Regenerate UI", self.regenerate_ui),
        )):
            DirectButton(
                parent=self.page_frame, text=label, text_font=ui.label_font,
                scale=ui.SMALL * .8, pos=((index - 1) * .7, 0, -.43),
                command=command,
            )
        DirectButton(
            parent=self.page_frame,
            text="[B] Back to Main Menu",
            text_font=ui.label_font,
            scale=ui.SMALL,
            pos=(0, 0, -.58),
            command=self.handle_back,
        )
        DirectLabel(
            parent=self.page_frame,
            text="Press F10 from any page to return here.",
            text_font=ui.label_font,
            text_scale=ui.SMALL,
            text_fg=ui.PAPER,
            pos=(0, 0, -.69),
            frameColor=(0, 0, 0, 0),
        )

    def select_page(self, state):
        if state in {value for _, value in self.PAGE_OPTIONS}:
            messenger.send("test_page_selected", [state])

    def regenerate_sounds(self):
        directory = ASSETS_DIR / "sfx"
        for kind in ("footstep", "button_click"):
            for index in range(1, 5):
                (directory / f"{kind}_{index}.wav").unlink(missing_ok=True)
        generate_sounds(directory)
        self.ui.reload_sounds()

    def regenerate_textures(self):
        directory = ASSETS_DIR / "textures"
        clear_generated_images(directory, ("gray_brick_[0-9]*.png", "cobblestone_road_[0-9]*.png",
                                           "room_exit_doorway.png"))
        textures = ensure_textures(directory)
        ensure_exit_doorway(textures["gray_brick"][0])

    def regenerate_ui(self):
        directory = ASSETS_DIR / "ui"
        clear_generated_images(directory, ("graph_sheet_*.png", "hand_box_*.png", "hand_radio_*.png",
                                           "hand_underline_*.png"))
        ensure_drawings(directory)
        ensure_paper(directory)

    def handle_back(self):
        messenger.send("test_pages_back")

    def destroy(self):
        self.ignoreAll()