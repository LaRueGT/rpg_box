"""UI navigation, page lifetime, and the optional test-page workflow."""

import sys

from protocol import requests
from ui.pages import chargen_page
from ui.pages import cover_page
from ui.pages import main_menu_page
from ui.pages import narrative_page
from ui.pages import slideshow
from ui.pages import test_pages_page
from tools.generate_drawings import ensure_drawings
from tools.generate_open_chest import ensure_open_chest
from tools.generate_paper import ensure_paper
from tools.generate_textures import ensure_textures

# NB: Panda3d FSM uses non-snake function naming with (enterState, exitState, filterState)
ENABLE_TEST_PAGES = True


class UiFsm:
    """Own menu, chargen, and test-page screens for the master FSM."""

    # state transition event handlers
    def handle_intro_done(self):
        self._ensure_sheet_assets()
        self.request("Cover")

    def handle_demo_done(self):
        if self._test_page_active:
            self.return_to_test_pages()
        else:
            self.request("Cover")

    def cover_play(self):
        """Connect and sign in to the server before showing the main menu."""
        if self.sign_in():
            self.request("Main")
        else:
            self.cover_page.show_error(self.client_session.error)

    def cover_demo(self):
        self.request("Demo")

    def handle_chargen_continue(self):
        self.request("ChargenP2")

    def handle_chargen_cancel(self):
        self.request("Main")

    def handle_chargen_done(self):
        self.request("Main")

    def main_chargen(self):
        self.request("Chargen")

    def main_party_assign(self):
        self.request("Party")

    def main_delete_character(self):
        self.request("DeleteCharacter")

    def main_view_character(self):
        self.request("CharacterSheet")

    def main_item_management(self):
        self.request("ItemManagement")

    def handle_party_done(self):
        self.request("Main")

    def handle_main_done(self):
        self.sign_out()
        sys.exit(0)

    def main_open_test_pages(self):
        if ENABLE_TEST_PAGES:
            if self._test_page_active:
                self.ignore("f10")
                self._restore_test_page_session()
            self.request("TestPages")

    def handle_test_page_selected(self, state):
        if not ENABLE_TEST_PAGES:
            return
        available_states = {
            value for _, value in test_pages_page.TestPagesPage.PAGE_OPTIONS
        }
        if state not in available_states:
            return

        self._start_test_page_session()
        if not self.client.send(requests.PrepareTestPage(state)).accepted:
            return
        self._combat_return_state = None
        self.accept("f10", self.return_to_test_pages)
        if state in ("Exploration", "Combat"):
            ensure_textures()
        if state == "Combat":
            self._combat_return_state = "TestPages"
        self.request(state)

    def handle_test_pages_back(self):
        if not ENABLE_TEST_PAGES:
            return
        self._combat_return_state = None
        self._restore_test_page_session()
        self.request("Main")

    def return_to_test_pages(self):
        if not ENABLE_TEST_PAGES or not self._test_page_active:
            return
        self.ignore("f10")
        self._combat_return_state = None
        self._restore_test_page_session()
        self.request("TestPages")

    def _start_test_page_session(self):
        if self.client is not None:
            self.client.send(requests.PrepareTestPage("Main"))
        self._test_page_active = True

    def _restore_test_page_session(self):
        if self._test_page_active and self.client is not None:
            self.client.send(requests.RestoreTestSandbox())
        self._test_page_active = False
        self._combat_return_state = None

    def enterIntro(self):
        self._sheet_assets_ready = False
        self.accept("slides_finished", self.handle_intro_done)
        slide_frame = self.ui.make_full_page_frame()
        self.intro_slideshow = slideshow.Slideshow(self.base_window, slide_frame)
        self.intro_slideshow.display_intro_sequence()
        self.base_window.taskMgr.doMethodLater(
            0.1, self._generate_sheet_assets, "generate-sheet-assets"
        )

    def _ensure_sheet_assets(self):
        if not self._sheet_assets_ready:
            ensure_drawings()
            ensure_paper()
            ensure_open_chest()
            self._sheet_assets_ready = True

    def _generate_sheet_assets(self, task):
        self._ensure_sheet_assets()
        return task.done

    def exitIntro(self):
        self.base_window.taskMgr.remove("generate-sheet-assets")
        self.base_window.taskMgr.remove("display_slides")
        self.ignore("escape")
        self.ignore("space")
        self.ignore("slides_finished")
        if self.intro_slideshow is not None:
            self.intro_slideshow.ignoreAll()
            self.intro_slideshow = None
        self.ui.clear_gui()

    def enterCover(self):
        self.accept("play_button_pressed", self.cover_play)
        self.accept("demo_button_pressed", self.cover_demo)
        self.cover_page = cover_page.CoverMenu(self.base_window, self.ui)
        self.cover_page.display_cover_menu()

    def exitCover(self):
        self.ignore("p")
        self.ignore("d")
        self.ignore("q")
        self.ignore("play_button_pressed")
        self.ignore("demo_button_pressed")
        if self.cover_page is not None:
            self.cover_page.ignoreAll()
            self.cover_page = None
        self.ui.clear_gui()

    def enterDemo(self):
        self.accept("demo_finished", self.handle_demo_done)
        self.narrative_page = narrative_page.Narrative(self.base_window, self.ui)
        self.narrative_page.display_dummy_narrative()

    def exitDemo(self):
        self.base_window.taskMgr.remove("display_narrative")
        self.ignore("escape")
        self.ignore("space")
        self.ignore("demo_finished")
        if self.narrative_page is not None:
            self.narrative_page.ignoreAll()
            self.narrative_page = None
        self.ui.clear_gui()

    def enterMain(self):
        self.accept("main_finished", self.handle_main_done)
        self.accept("chargen_button_pressed", self.main_chargen)
        self.accept("party_assign_button_pressed", self.main_party_assign)
        self.accept("delete_character_button_pressed", self.main_delete_character)
        self.accept("view_character_button_pressed", self.main_view_character)
        self.accept("begin_adventuring_button_pressed", self.main_begin_adventuring)
        if ENABLE_TEST_PAGES:
            self.accept("test_pages_requested", self.main_open_test_pages)
        self.client.refresh()
        self.main_menu = main_menu_page.MainMenu(
            self.base_window,
            self.ui,
            self.client,
            enable_test_pages=ENABLE_TEST_PAGES,
        )
        self.main_menu.display_main_menu()

    def exitMain(self):
        self.ignore("escape")
        self.ignore("space")
        self.ignore("main_finished")
        self.ignore("chargen_button_pressed")
        self.ignore("party_assign_button_pressed")
        self.ignore("delete_character_button_pressed")
        self.ignore("view_character_button_pressed")
        self.ignore("begin_adventuring_button_pressed")
        self.ignore("test_pages_requested")
        if self.main_menu is not None:
            self.main_menu.ignoreAll()
            self.main_menu = None
        self.ui.clear_gui()

    def enterTestPages(self):
        if not ENABLE_TEST_PAGES:
            self.request("Main")
            return
        self.ignore("f10")
        self.accept("test_page_selected", self.handle_test_page_selected)
        self.accept("test_pages_back", self.handle_test_pages_back)
        self.test_pages_page = test_pages_page.TestPagesPage(self.base_window, self.ui)

    def exitTestPages(self):
        self.ignore("test_page_selected")
        self.ignore("test_pages_back")
        if self.test_pages_page is not None:
            self.test_pages_page.destroy()
            self.test_pages_page = None
        self.ui.clear_gui()

    def enterChargen(self):
        self.accept("chargen_continue", self.handle_chargen_continue)
        self.accept("chargen_cancel", self.handle_chargen_cancel)
        self.chargen_screen = chargen_page.Chargen(
            self.base_window, self.ui, self.client
        )
        self.chargen_screen.display_first_page()

    def exitChargen(self):
        self.ignore("escape")
        self.ignore("chargen_continue")
        self.ignore("chargen_cancel")
        if self.chargen_screen is not None:
            self.chargen_screen.destroy()
            self.chargen_screen = None
        self.ui.clear_gui()

    def enterChargenP2(self):
        self.accept("chargen_done", self.handle_chargen_done)
        self.accept("chargen_cancel", self.handle_chargen_cancel)
        self.chargen_screen = chargen_page.Chargen(
            self.base_window, self.ui, self.client, second_page=True
        )
        self.chargen_screen.display_second_page()

    def exitChargenP2(self):
        self.ignore("escape")
        self.ignore("chargen_done")
        self.ignore("chargen_cancel")
        if self.chargen_screen is not None:
            self.chargen_screen.destroy()
            self.chargen_screen = None
        self.ui.clear_gui()
