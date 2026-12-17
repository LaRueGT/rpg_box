from direct.showbase.DirectObject import DirectObject
from direct.gui.DirectGui import DirectButton, DirectFrame, DirectLabel
from direct.showbase.MessengerGlobal import messenger
from datetime import date
from pathlib import Path
import subprocess
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def latest_commit_date():
    try:
        result = subprocess.run(
            ["git", "-C", str(PROJECT_ROOT), "log", "-1", "--format=%cs"],
            check=True, capture_output=True, text=True,
        )
        return date.fromisoformat(result.stdout.strip()).strftime("%m/%d/%Y")
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


class CoverMenu(DirectObject):
    def __init__(self, base, ui):
        super().__init__()
        #setup
        self.base_window = base
        self.ui = ui
        self.cover_label_frame = DirectFrame(parent=ui.base_frame,
                                             frameColor=(.25, .25, .25, 1),
                                             frameSize=ui.SAFE)
        self.cover_label = DirectLabel(parent=self.cover_label_frame,
                                       text="Initial Text", text_font=ui.label_font,
                                       text_scale=(ui.TITLE, ui.TITLE), text_fg=ui.GOLD,
                                       text_align=2, pos=(0, 0, 0.12), frameColor=(0, 0, 0, 0))
        self.button_frame = ui.make_button_row()
        self.accept('p', self.handle_play_button)
        self.accept('d', self.handle_demo_button)
        self.accept('q', self.handle_quit_button)
        self.accept('escape', self.handle_quit_button)

    #button handlers
    def handle_play_button(self):
        messenger.send('play_button_pressed')

    def handle_demo_button(self):
        self.ignore('d')
        messenger.send('demo_button_pressed')

    def handle_quit_button(self):
        self.ignore('q')
        sys.exit(0)

    def display_cover_menu(self):
        commit_date = latest_commit_date()
        self.cover_label.setText(f"RPG Box v0 {commit_date}" if commit_date else "RPG Box v0")
        play_button = self.ui.make_button(self.button_frame, "Play", self.handle_play_button, hotkey=True)
        demo_button = self.ui.make_button(self.button_frame, "Demo", self.handle_demo_button, hotkey=True)
        quit_button = self.ui.make_button(self.button_frame, "Quit", self.handle_quit_button, hotkey=True)
        self.button_frame.addItem(play_button)
        self.button_frame.addItem(demo_button)
        self.button_frame.addItem(quit_button)
