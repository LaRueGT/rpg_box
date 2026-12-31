"""Party, encounter, inventory, and exploration flow for the master FSM."""

from ui.pages import camp_page
from ui.pages import character_sheet_page
from ui.pages import delete_character_page
from ui.pages import exploration_page
from ui.pages import item_management_page
from ui.pages import matte_menu_page
from ui.pages import party_assign_page
from ui.drama_roll_dialog import DramaRollDialog
from rules import adventure, camp_rules
from rules import encounter_data, encounter_rules
from rules.encounters import drama_roll
from tools.generate_stone_doorway import ensure_stone_doorway
from tools.generate_textures import ensure_textures


def adventure_state(game_session):
    if game_session.active_encounter_id:
        encounter = encounter_data.ENCOUNTERS.get(game_session.active_encounter_id)
        if encounter is None or encounter.drama_roll is None:
            return "Encounter"
        if game_session.area_id != adventure.FIRST_ROOM_ID:
            return "Encounter"
    return (
        "Exploration"
        if game_session.area_id == adventure.FIRST_ROOM_ID
        else "MatteMenu"
    )


class AdventureFsm:
    """Own adventure screens and the party/inventory camp screens."""

    def main_begin_adventuring(self):
        if self.adventure_party.members:
            ensure_textures()
            if (
                self.game_session.pending_treasure is not None
                or self.game_session.pending_shop is not None
            ):
                self.request("TreasureManagement")
                return
            if (
                self.game_session.area_id == adventure.DUNGEON_ENTRANCE_ID
                and self.game_session.active_encounter_id is None
            ):
                encounter_rules.enter_encounter(
                    self.game_session, adventure.ENTRANCE_DOOR_ENCOUNTER_ID
                )
            self.request(adventure_state(self.game_session))

    def handle_delete_characters(self, characters):
        party_members = set(self.adventure_party.members)
        characters_to_delete = {
            character for character in characters if character not in party_members
        }
        self.character_list[:] = [
            character
            for character in self.character_list
            if character not in characters_to_delete
        ]
        self.request("Main")

    def enterMatteMenu(self):
        self.accept("main_menu_requested", self.handle_party_done)
        self.accept("matte_menu_choice", self.handle_matte_menu_choice)
        ensure_stone_doorway()
        self.matte_menu_page = matte_menu_page.MatteMenu(
            self.base_window,
            self.ui,
            self.game_session,
            scene=adventure.scene_for_session(self.game_session),
        )
        self.matte_menu_page.display()

    def handle_matte_menu_choice(self, choice):
        result = adventure.apply_choice(self.game_session, choice)
        if result.accepted and result.scene is not None:
            if self.game_session.area_id == adventure.FIRST_ROOM_ID:
                self.request("Exploration")
            elif self.matte_menu_page is not None:
                self.matte_menu_page.show_scene(result.scene)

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
        self.accept("exploration_choice", self.handle_exploration_choice)
        self.accept("encounter_started", self.handle_encounter_started)
        self.accept("combat_test_requested", self.handle_combat_test_requested)
        self.accept("camp_requested", self.handle_camp_requested)
        self.exploration_page = exploration_page.ExplorationPage(
            self.base_window,
            self.ui,
            self.game_session,
            scene=adventure.scene_for_session(self.game_session),
        )
        self.exploration_page.selected_member_index = self._camp_selected_member
        self._camp_selected_member = 0
        self.exploration_page.display()
        encounter = encounter_data.ENCOUNTERS.get(self.game_session.active_encounter_id)
        if encounter is not None and encounter.drama_roll is not None:
            self._show_drama_roll(encounter)

    def handle_exploration_choice(self, choice):
        result = adventure.apply_choice(self.game_session, choice)
        if (
            result.accepted
            and self.game_session.area_id == adventure.DUNGEON_ENTRANCE_ID
        ):
            self.request("MatteMenu")

    def handle_encounter_started(self, encounter_id):
        if encounter_id == self.game_session.active_encounter_id:
            encounter = encounter_data.ENCOUNTERS.get(encounter_id)
            if encounter is not None and encounter.drama_roll is not None:
                self._show_drama_roll(encounter)
            else:
                self.request("Encounter")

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
            lambda: drama_roll.roll_drama_encounter(
                self.game_session,
                encounter.id,
            ),
            self._complete_drama_roll,
            result=self.game_session.drama_roll_result,
        )

    def _destroy_drama_roll_dialog(self):
        if self.exploration_page is not None:
            self.exploration_page._modal_active = False
        if self.matte_menu_page is not None:
            self.matte_menu_page._modal_active = False
        if self.drama_roll_dialog is not None:
            self.drama_roll_dialog.destroy()
            self.drama_roll_dialog = None

    def _complete_drama_roll(self):
        encounter_id = self.game_session.active_encounter_id
        if not drama_roll.complete_drama_encounter(self.game_session, encounter_id):
            return False
        self._destroy_drama_roll_dialog()
        if self.state == "Exploration" and self.exploration_page is not None:
            self.exploration_page.show_scene(
                adventure.scene_for_session(self.game_session)
            )
        else:
            self.request("MatteMenu")
        return True

    def exitExploration(self):
        self.ignore("main_menu_requested")
        self.ignore("exploration_choice")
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
        if camp_rules.can_camp(self.game_session):
            self._camp_selected_member = self.exploration_page.selected_member_index
            self.request("Camp")

    def enterCamp(self):
        self.accept("camp_done", self.handle_camp_done)
        self.accept("encounter_started", self.handle_camp_interrupted)
        ensure_stone_doorway()
        self.camp_page = camp_page.CampPage(
            self.base_window,
            self.ui,
            self.game_session,
            selected_member_index=self._camp_selected_member,
        )
        self._camp_selected_member = 0
        self.camp_page.display()

    def handle_camp_done(self):
        self._camp_selected_member = self.camp_page.selected_member_index
        self.request(adventure_state(self.game_session))

    def handle_camp_interrupted(self, encounter_id):
        if encounter_id == self.game_session.active_encounter_id:
            self.request(adventure_state(self.game_session))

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
        encounter = encounter_data.ENCOUNTERS[self.game_session.active_encounter_id]
        if encounter.art == "assets/scenes/stone_doorway.png":
            ensure_stone_doorway()
        scene = encounter.scene()
        if self.game_session.encounter_report:
            scene["pages"][0]["text"] += "\n" + self.game_session.encounter_report
        self.matte_menu_page = matte_menu_page.MatteMenu(
            self.base_window,
            self.ui,
            self.game_session,
            scene=scene,
        )
        self.matte_menu_page.display()
        if encounter.drama_roll is not None:
            self._show_drama_roll(encounter)

    def handle_encounter_choice(self, choice):
        if encounter_rules.resolve_encounter(self.game_session, choice):
            if (
                self.game_session.pending_treasure is not None
                or self.game_session.pending_shop is not None
            ):
                self.request("TreasureManagement")
                return
            if self.game_session.area_id == adventure.DUNGEON_ENTRANCE_ID:
                encounter_rules.enter_encounter(
                    self.game_session, adventure.ENTRANCE_DOOR_ENCOUNTER_ID
                )
            self.request(adventure_state(self.game_session))

    def exitEncounter(self):
        self._destroy_drama_roll_dialog()
        self.exitMatteMenu()

    def enterParty(self):
        self.accept("main_menu_requested", self.handle_party_done)
        party_page = party_assign_page.PartyAssign(
            self.base_window, self.ui, self.character_list, self.adventure_party
        )
        party_page.display_party_assign()

    def exitParty(self):
        self.ignore("main_menu_requested")
        self.ui.clear_gui()

    def enterDeleteCharacter(self):
        self.accept("delete_characters_requested", self.handle_delete_characters)
        self.accept("main_menu_requested", self.handle_party_done)
        delete_page = delete_character_page.DeleteCharacter(
            self.base_window,
            self.ui,
            self.character_list,
            self.adventure_party,
        )
        delete_page.display_delete_characters()

    def exitDeleteCharacter(self):
        self.ignore("delete_characters_requested")
        self.ignore("main_menu_requested")
        self.ui.clear_gui()

    def enterCharacterSheet(self):
        self.accept("main_menu_requested", self.handle_party_done)
        self.accept("item_management_requested", self.main_item_management)
        character_sheet = character_sheet_page.CharacterSheet(
            self.base_window,
            self.ui,
            self.character_list,
        )
        character_sheet.display_character_sheet()

    def exitCharacterSheet(self):
        self.ignore("main_menu_requested")
        self.ignore("item_management_requested")
        self.ignore("escape")
        self.ui.clear_gui()

    def enterItemManagement(self):
        self.accept("main_menu_requested", self.handle_party_done)
        item_page = item_management_page.ItemManagement(
            self.base_window,
            self.ui,
            self.adventure_party.members or self.character_list,
        )
        item_page.display()

    def exitItemManagement(self):
        self.ignore("main_menu_requested")
        self.ignore("escape")
        self.ui.clear_gui()

    def enterTreasureManagement(self):
        self.accept("treasure_done", self.handle_treasure_done)
        shop_id = self.game_session.pending_shop
        item_page = item_management_page.ItemManagement(
            self.base_window,
            self.ui,
            self.adventure_party.members,
            available_items=self.game_session.pending_treasure,
            done_event="treasure_done",
            party=self.adventure_party,
            shop=self.game_session.shop_states[shop_id]
            if shop_id is not None
            else None,
        )
        item_page.display()

    def handle_treasure_done(self):
        self.game_session.pending_treasure = None
        self.game_session.pending_shop = None
        if self.game_session.area_id == adventure.DUNGEON_ENTRANCE_ID:
            encounter_rules.enter_encounter(
                self.game_session, adventure.ENTRANCE_DOOR_ENCOUNTER_ID
            )
        self.request(adventure_state(self.game_session))

    def exitTreasureManagement(self):
        self.ignore("treasure_done")
        self.ignore("escape")
        self.ui.clear_gui()
