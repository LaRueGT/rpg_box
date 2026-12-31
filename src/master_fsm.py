"""Coordinate UI, adventure, and combat screens through one Panda3D FSM."""

from direct.fsm.FSM import FSM
from direct.showbase.DirectObject import DirectObject

from adventure_fsm import AdventureFsm
from combat_fsm import CombatFsm
from local_game import LocalGame
from ui import gui
import ui_fsm
from ui_fsm import ENABLE_TEST_PAGES, UiFsm

# Re-exported so callers can keep reading the flag from the master module.
__all__ = ["ENABLE_TEST_PAGES", "MasterFSM"]


class MasterFSM(UiFsm, AdventureFsm, CombatFsm, FSM, DirectObject):
    def __init__(self, base, game=None):
        FSM.__init__(self, "MasterFSM")
        self.base_window = base
        self.ui = gui.GuiRoot(self.base_window, test_mode=ENABLE_TEST_PAGES)
        self.chargen_screen = None
        self.main_menu = None
        self.attach(game if game is not None else LocalGame())
        self.matte_menu_page = None
        self._shown_encounter_id = None
        self.exploration_page = None
        self.drama_roll_dialog = None
        self.combat_page = None
        self.camp_page = None
        self.item_page = None
        self.sheet_page = None
        self._camp_selected_member = 0
        self.intro_slideshow = None
        self.cover_page = None
        self.narrative_page = None
        self.test_pages_page = None
        self._test_page_active = False
        self._combat_return_state = None
        self._sheet_assets_ready = False
        if ui_fsm.ENABLE_TEST_PAGES:
            self._ensure_sheet_assets()
            # Test mode skips the cover, where sign-in normally happens.
            if self.sign_in():
                self.request("Main")
            else:
                self.request("Cover")
                self.cover_page.show_error(self.client_session.error)
        else:
            self.request("Intro")

    def attach(self, game):
        """Choose the game to sign in to later."""
        self._game = game
        self.client_session = game.client_session
        self.client = None

    def sign_in(self):
        """Connect to the server and follow the updates it pushes."""
        if self.client is None:
            self.client = self.client_session.sign_in()
            if self.client is None:
                return False
            self.client.subscribe(self.handle_adventure_update)
        return True

    def sign_out(self):
        self.client_session.sign_out()
        self.client = None
