"""Coordinate UI, adventure, and combat screens through one Panda3D FSM."""

from direct.fsm.FSM import FSM
from direct.showbase.DirectObject import DirectObject

from adventure_fsm import AdventureFsm
from combat_fsm import CombatFsm
from model import party
from model.game_session import GameSession
from ui import gui
import ui_fsm
from ui_fsm import ENABLE_TEST_PAGES, UiFsm

# Re-exported so callers can keep reading the flag from the master module.
__all__ = ["ENABLE_TEST_PAGES", "MasterFSM"]


class MasterFSM(UiFsm, AdventureFsm, CombatFsm, FSM, DirectObject):
    def __init__(self, base):
        FSM.__init__(self, "MasterFSM")
        self.base_window = base
        self.ui = gui.GuiRoot(self.base_window)
        self.chargen_screen = None
        self.main_menu = None
        self.character_list = []
        self.adventure_party = party.Party()
        self.game_session = GameSession(self.adventure_party)
        self.matte_menu_page = None
        self.exploration_page = None
        self.drama_roll_dialog = None
        self.combat_page = None
        self.camp_page = None
        self._camp_selected_member = 0
        self.intro_slideshow = None
        self.cover_page = None
        self.narrative_page = None
        self.test_pages_page = None
        self._test_page_original_state = None
        self._test_page_active = False
        self._combat_return_state = None
        self._test_chargen_character = None
        self._sheet_assets_ready = False
        if ui_fsm.ENABLE_TEST_PAGES:
            self._ensure_sheet_assets()
            self.request("Main")
        else:
            self.request("Intro")
