from pathlib import Path

from direct.showbase.DirectObject import DirectObject
from direct.showbase.MessengerGlobal import messenger
from panda3d.core import TexturePool

from tools.generate_drawings import ensure_drawings
from tools.generate_open_chest import ensure_open_chest
from tools.generate_paper import ensure_paper
from tools.generate_sounds import generate_sounds
from tools.generate_synth import generate_synth
from tools.generate_textures import ensure_exit_doorway, ensure_textures
from ui.layout import LayoutLoader, ui_layout_values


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
        self.layout_loader = LayoutLoader(
            self,
            ui,
            values=ui_layout_values(ui),
            handlers={"select_page": self.select_page, "handle_back": self.handle_back},
        )
        self.widgets = self.layout_loader.load("test_pages.xml")
        self.page_frame = self.widgets["page_frame"]
        for index, (label, state) in enumerate(self.PAGE_OPTIONS):
            self.layout_loader.instantiate_template(
                "page_button",
                f"page_option_{index}",
                values={
                    "button_text": label,
                    "callback_args": [state],
                    "grid_row": index // 4,
                    "grid_column": index % 4,
                },
            )
        for index, (label, command) in enumerate(
            (
                ("Regenerate Sounds", self.regenerate_sounds),
                ("Regenerate Textures", self.regenerate_textures),
                ("Regenerate UI", self.regenerate_ui),
            )
        ):
            self.layout_loader.instantiate_template(
                "tool_button",
                f"tool_option_{index}",
                values={
                    "button_text": label,
                    "button_command": command,
                    "grid_row": (len(self.PAGE_OPTIONS) + index) // 4,
                    "grid_column": (len(self.PAGE_OPTIONS) + index) % 4,
                },
            )

    def select_page(self, state):
        if state in {value for _, value in self.PAGE_OPTIONS}:
            messenger.send("test_page_selected", [state])

    def regenerate_sounds(self):
        directory = ASSETS_DIR / "sfx"
        for kind in ("footstep", "button_click", "dice_roll", "coin_ting"):
            for index in range(1, 5):
                (directory / f"{kind}_{index}.wav").unlink(missing_ok=True)
        generate_sounds(directory)
        music_dir = ASSETS_DIR / "music"
        sfx_dir = ASSETS_DIR / "sfx"
        for path in list(music_dir.glob("*.wav")) + list(sfx_dir.glob("synth_*.wav")):
            path.unlink(missing_ok=True)
        generate_synth(ASSETS_DIR)
        self.ui.reload_sounds()

    def regenerate_textures(self):
        directory = ASSETS_DIR / "textures"
        clear_generated_images(
            directory,
            (
                "gray_brick_[0-9]*.png",
                "cobblestone_road_[0-9]*.png",
                "room_exit_doorway.png",
            ),
        )
        textures = ensure_textures(directory)
        ensure_exit_doorway(textures["gray_brick"][0])

    def regenerate_ui(self):
        directory = ASSETS_DIR / "ui"
        clear_generated_images(
            directory,
            (
                "graph_sheet_*.png",
                "hand_box_*.png",
                "hand_radio_*.png",
                "hand_underline_*.png",
                "open_chest_item_management.png",
            ),
        )
        ensure_drawings(directory)
        ensure_paper(directory)
        ensure_open_chest(directory)

    def handle_back(self):
        messenger.send("test_pages_back")

    def destroy(self):
        self.ignoreAll()
