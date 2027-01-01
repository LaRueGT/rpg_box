"""Tactical combat presentation flow for the master FSM.

Combat rules are not implemented yet. This module owns the current test-view
entry, return path, and page lifetime so a later combat lifecycle has a home
that is separate from menus and adventure routing.
"""

from ui.pages import combat_page


class CombatFsm:
    """Show the combat test view and return to its caller."""

    def handle_combat_test_requested(self):
        self._combat_return_state = "Exploration"
        self.request("Combat")

    def enterCombat(self):
        self.accept("combat_done", self.handle_combat_done)
        # This test view only returns to its caller; it does not resolve an authored combat effect.
        self.combat_page = combat_page.CombatPage(
            self.base_window,
            self.ui,
            self.client,
        )
        self.combat_page.display()
        self.ui.play_combat_music()

    def handle_combat_done(self):
        return_state = self._combat_return_state
        self._combat_return_state = None
        if return_state == "TestPages":
            self.return_to_test_pages()
        else:
            self.request("Exploration")

    def exitCombat(self):
        self.ignore("combat_done")
        self.ui.stop_music()
        if self.client is not None:
            self.client.end_combat()
        if self.combat_page is not None:
            self.combat_page.destroy()
            self.combat_page = None
        self.ui.clear_gui()
