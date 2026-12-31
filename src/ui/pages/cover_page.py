from direct.showbase.DirectObject import DirectObject
from direct.showbase.MessengerGlobal import messenger
from datetime import date
from pathlib import Path
import subprocess
import sys

from ui.layout import LayoutLoader, ui_layout_values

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
        self.layout = LayoutLoader(
            self, ui, values=ui_layout_values(ui),
            handlers={
                "handle_play_button": self.handle_play_button,
                "handle_demo_button": self.handle_demo_button,
                "handle_quit_button": self.handle_quit_button,
            },
        )
        self.widgets = self.layout.load("cover.xml")
        self.cover_label_frame = self.widgets["cover_label_frame"]
        self.cover_label = self.widgets["cover_label"]
        self.button_frame = self.widgets["button_frame"]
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

    def show_error(self, message):
        self.cover_label.setText(message)
