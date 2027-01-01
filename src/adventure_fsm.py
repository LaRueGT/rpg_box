"""Party, encounter, inventory, and exploration flow for the master FSM.

Adventure handlers send requests through `self.client` and show the screen for
the phase the server reports.
"""

from ui.pages import camp_page
from ui.pages import character_sheet_page
from ui.pages import delete_character_page
from ui.pages import exploration_page
from ui.pages import item_management_page
from ui.pages import matte_menu_page
from ui.pages import party_assign_page
from ui.drama_roll_dialog import DramaRollDialog
from protocol import requests
from protocol.views import Phase
from tools.generate_stone_doorway import ensure_stone_doorway
from tools.generate_textures import ensure_textures


PHASE_SCREENS = {
    Phase.SCENE: "MatteMenu",
    Phase.EXPLORATION: "Exploration",
    Phase.CAMP: "Camp",
    Phase.ENCOUNTER: "Encounter",
    Phase.DISTRIBUTION: "TreasureManagement",
}
ADVENTURE_SCREENS = frozenset(PHASE_SCREENS.values())


def adventure_state(state):
    """Return the screen that presents an adventure state."""
    if state.phase is Phase.DRAMA_ROLL:
        # A drama roll overlays the 3D view when the area has one.
        return "Exploration" if state.map_id is not None else "Encounter"
    return PHASE_SCREENS[state.phase]


class AdventureFsm:
    """Own adventure screens and the party/inventory camp screens."""

    def _send_and_follow(self, request):
        """Send a request and, if accepted, show the resulting screen."""
        response = self.client.send(request)
        if response.accepted:
            self.request(adventure_state(response.state))
        return response

    def handle_adventure_update(self, state):
        """Follow a change that another player caused."""
        if self.state == "Main":
            self.main_menu.update_party_display()
            return
        if self.state == "CharacterSheet":
            self.sheet_page.refresh_sheet()
            return
        if self.state == "ItemManagement":
            if state.phase is Phase.DISTRIBUTION:
                self.request("TreasureManagement")
            else:
                self.item_page.refresh()
            return
        if self.state not in ADVENTURE_SCREENS:
            return
        screen = adventure_state(state)
        if screen == self.state == "Exploration" and state.encounter is None:
            self._destroy_drama_roll_dialog()
            self.exploration_page.refresh_state()
        elif screen == self.state == "Camp":
            self.camp_page.show_scene(self.camp_page.scene)
        elif screen == self.state == "TreasureManagement":
            self.item_page.refresh()
        else:
            self.request(screen)

    def main_begin_adventuring(self):
        response = self.client.send(requests.BeginAdventure())
        if response.accepted:
            ensure_textures()
            self.request(adventure_state(response.state))

    def enterMatteMenu(self):
        self.accept("main_menu_requested", self.handle_party_done)
        self.accept("matte_menu_choice", self.handle_matte_menu_choice)
        ensure_stone_doorway()
        self.matte_menu_page = matte_menu_page.MatteMenu(
            self.base_window,
            self.ui,
            self.client,
            scene=self.client.refresh().scene,
        )
        self.matte_menu_page.display()

    def handle_matte_menu_choice(self, choice):
        response = self.client.send(requests.ChooseSceneOption(choice))
        if not response.accepted:
            return
        screen = adventure_state(response.state)
        if screen != "MatteMenu":
            self.request(screen)
        elif self.matte_menu_page is not None:
            self.matte_menu_page.show_scene(response.state.scene)

    def exitMatteMenu(self):
        self.ignore("main_menu_requested")
        self.ignore("matte_menu_choice")
        self.ignore("enter")
        self.ignore("space")
        self.ignore("escape")
        if self.matte_menu_page is not None:
            self.matte_menu_page.destroy()
        self.ui.clear_gui()
        self.matte_menu_page = None

    def enterExploration(self):
        self.accept("main_menu_requested", self.handle_party_done)
        self.accept("exploration_exit_requested", self.handle_exploration_exit)
        self.accept("encounter_started", self.handle_encounter_started)
        self.accept("combat_test_requested", self.handle_combat_test_requested)
        self.accept("camp_requested", self.handle_camp_requested)
        state = self.client.refresh()
        self.exploration_page = exploration_page.ExplorationPage(
            self.base_window,
            self.ui,
            self.client,
            scene=state.scene,
        )
        self.exploration_page.selected_member_index = self._camp_selected_member
        self._camp_selected_member = 0
        self.exploration_page.display()
        if state.phase is Phase.DRAMA_ROLL:
            self._show_drama_roll(state.encounter)

    def handle_exploration_exit(self):
        self._send_and_follow(requests.LeaveArea())

    def handle_encounter_started(self, encounter_id):
        state = self.client.state
        if state.encounter is None or state.encounter.id != encounter_id:
            return
        if state.phase is Phase.DRAMA_ROLL:
            self._show_drama_roll(state.encounter)
        else:
            self.request(adventure_state(state))

    def _show_drama_roll(self, encounter):
        if self.drama_roll_dialog is not None:
            return
        page = self.exploration_page or self.matte_menu_page
        if page is None:
            return
        page._modal_active = True
        self.drama_roll_dialog = DramaRollDialog(
            self.base_window,
            self.ui,
            encounter,
            lambda: self._roll_drama(encounter.id),
            lambda: self._complete_drama_roll(encounter.id),
            result=encounter.drama_result,
        )

    def _roll_drama(self, encounter_id):
        response = self.client.send(requests.RollDrama(encounter_id))
        return response.state.encounter.drama_result if response.accepted else None

    def _destroy_drama_roll_dialog(self):
        if self.exploration_page is not None:
            self.exploration_page._modal_active = False
        if self.matte_menu_page is not None:
            self.matte_menu_page._modal_active = False
        if self.drama_roll_dialog is not None:
            self.drama_roll_dialog.destroy()
            self.drama_roll_dialog = None

    def _complete_drama_roll(self, encounter_id):
        response = self.client.send(requests.CompleteDrama(encounter_id))
        if not response.accepted:
            return False
        self._destroy_drama_roll_dialog()
        screen = adventure_state(response.state)
        if screen == self.state == "Exploration" and self.exploration_page is not None:
            self.exploration_page.show_scene(response.state.scene)
        else:
            self.request(screen)
        return True

    def exitExploration(self):
        self.ignore("main_menu_requested")
        self.ignore("exploration_exit_requested")
        self.ignore("encounter_started")
        self.ignore("combat_test_requested")
        self.ignore("camp_requested")
        self.ignore("enter")
        self.ignore("space")
        self.ignore("escape")
        self._destroy_drama_roll_dialog()
        if self.exploration_page is not None:
            self.exploration_page.destroy()
            self.exploration_page = None
        self.ui.clear_gui()

    def handle_camp_requested(self):
        response = self.client.send(requests.MakeCamp())
        if response.accepted:
            self._camp_selected_member = self.exploration_page.selected_member_index
            self.request(adventure_state(response.state))

    def enterCamp(self):
        self.accept("camp_done", self.handle_camp_done)
        self.accept("encounter_started", self.handle_camp_interrupted)
        ensure_stone_doorway()
        self.camp_page = camp_page.CampPage(
            self.base_window,
            self.ui,
            self.client,
            selected_member_index=self._camp_selected_member,
        )
        self._camp_selected_member = 0
        self.camp_page.display()
        self.ui.play_camp_music()

    def handle_camp_done(self):
        self._camp_selected_member = self.camp_page.selected_member_index
        response = self.client.send(requests.BreakCamp())
        self.request(adventure_state(response.state))

    def handle_camp_interrupted(self, encounter_id):
        state = self.client.state
        if state.encounter is not None and state.encounter.id == encounter_id:
            self.request(adventure_state(state))

    def exitCamp(self):
        self.ignore("camp_done")
        self.ignore("encounter_started")
        if self.camp_page is not None:
            self.camp_page.destroy()
            self.camp_page = None
        self.ui.clear_gui()

    def enterEncounter(self):
        self.accept("main_menu_requested", self.handle_party_done)
        self.accept("matte_menu_choice", self.handle_encounter_choice)
        state = self.client.refresh()
        self._shown_encounter_id = state.encounter.id
        if any(page.art == "assets/scenes/stone_doorway.png" for page in state.scene.pages):
            ensure_stone_doorway()
        self.matte_menu_page = matte_menu_page.MatteMenu(
            self.base_window,
            self.ui,
            self.client,
            scene=state.scene,
        )
        self.matte_menu_page.display()
        if state.encounter is not None:
            self.ui.play_encounter_music(state.encounter.subtype)
        if state.phase is Phase.DRAMA_ROLL:
            self._show_drama_roll(state.encounter)

    def handle_encounter_choice(self, choice):
        self._send_and_follow(
            requests.ChooseEncounterOption(self._shown_encounter_id, choice)
        )

    def exitEncounter(self):
        self._destroy_drama_roll_dialog()
        self.exitMatteMenu()

    def enterParty(self):
        self.accept("main_menu_requested", self.handle_party_done)
        self.client.refresh()
        party_page = party_assign_page.PartyAssign(
            self.base_window, self.ui, self.client
        )
        party_page.display_party_assign()

    def exitParty(self):
        self.ignore("main_menu_requested")
        self.ui.clear_gui()

    def enterDeleteCharacter(self):
        self.accept("main_menu_requested", self.handle_party_done)
        self.client.refresh()
        delete_page = delete_character_page.DeleteCharacter(
            self.base_window, self.ui, self.client
        )
        delete_page.display_delete_characters()

    def exitDeleteCharacter(self):
        self.ignore("main_menu_requested")
        self.ui.clear_gui()

    def enterCharacterSheet(self):
        self.accept("main_menu_requested", self.handle_party_done)
        self.accept("item_management_requested", self.handle_items_requested)
        self.sheet_page = character_sheet_page.CharacterSheet(
            self.base_window, self.ui, self.client
        )
        self.sheet_page.display_character_sheet()

    def exitCharacterSheet(self):
        self.ignore("main_menu_requested")
        self.ignore("item_management_requested")
        self.ignore("escape")
        if self.sheet_page is not None:
            self.sheet_page.destroy()
        self.sheet_page = None
        self.ui.clear_gui()

    def handle_items_requested(self):
        # Unfinished treasure or shopping takes over item management.
        if self.client.refresh().phase is Phase.DISTRIBUTION:
            self.request("TreasureManagement")
        else:
            self.main_item_management()

    def enterItemManagement(self):
        self.accept("main_menu_requested", self.handle_party_done)
        self.client.refresh()
        self.item_page = item_management_page.ItemManagement(
            self.base_window, self.ui, self.client
        )
        self.item_page.display()

    def exitItemManagement(self):
        self.ignore("main_menu_requested")
        self.ignore("escape")
        if self.item_page is not None:
            self.item_page.destroy()
        self.item_page = None
        self.ui.clear_gui()

    def enterTreasureManagement(self):
        self.accept("treasure_done", self.handle_treasure_done)
        self.client.refresh()
        self.item_page = item_management_page.ItemManagement(
            self.base_window, self.ui, self.client, done_event="treasure_done"
        )
        self.item_page.display()

    def handle_treasure_done(self):
        response = self.client.send(requests.FinishDistribution())
        self.request(adventure_state(response.state))

    def exitTreasureManagement(self):
        self.ignore("treasure_done")
        self.ignore("escape")
        if self.item_page is not None:
            self.item_page.destroy()
        self.item_page = None
        self.ui.clear_gui()
