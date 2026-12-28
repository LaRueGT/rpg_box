# panda3d
# python
import sys
from copy import deepcopy

from direct.fsm.FSM import FSM
from direct.showbase.DirectObject import DirectObject

from ui import gui

from ui.pages import chargen_page
from ui.pages import character_sheet_page
from ui.pages import item_management_page
from ui.pages import cover_page
from ui.pages import delete_character_page
from ui.pages import main_menu_page
from ui.pages import narrative_page
from ui.pages import matte_menu_page
from ui.pages import exploration_page
from ui.pages import combat_page
from ui.pages import party_assign_page
from ui.pages import slideshow
from ui.pages import test_pages_page
from ui.drama_roll_dialog import DramaRollDialog
from model import party
from model.alignment import Alignment
from model.character import Character
from model.game_session import GameSession
from model.inventory import Inventory
from model.item import EquipmentSlot, Item, ItemType
from model.pcclass import PCClass
from model.race import Race
from rules import adventure
from rules import encounters
from rules import combat_rules, equipment_rules, leveling_rules
from tools.generate_drawings import ensure_drawings
from tools.generate_paper import ensure_paper
from tools.generate_stone_doorway import ensure_stone_doorway
from tools.generate_textures import ensure_textures

# NB: Panda3d FSM uses non-snake function naming with (enterState, exitState, filterState)
ENABLE_TEST_PAGES = True


def _adventure_state(game_session):
    if game_session.active_encounter_id:
        encounter = encounters.ENCOUNTERS.get(game_session.active_encounter_id)
        if encounter is None or encounter.drama_roll is None:
            return "Encounter"
        if game_session.area_id != adventure.FIRST_ROOM_ID:
            return "Encounter"
    return (
        "Exploration"
        if game_session.area_id == adventure.FIRST_ROOM_ID
        else "MatteMenu"
    )


class MasterFSM(FSM, DirectObject):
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
        self.intro_slideshow = None
        self.cover_page = None
        self.narrative_page = None
        self.test_pages_page = None
        self._test_page_original_state = None
        self._test_page_active = False
        self._combat_return_state = None
        self._test_chargen_character = None
        self._sheet_assets_ready = False
        if ENABLE_TEST_PAGES:
            self._ensure_sheet_assets()
            self.request("Main")
        else:
            self.request("Intro")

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
        self.request("Main")

    def cover_demo(self):
        self.request("Demo")

    def handle_chargen_continue(self):
        self.request("ChargenP2")

    def handle_chargen_cancel(self):
        self.request("Main")

    def handle_chargen_done(self, character_obj):
        print(f"Adding {character_obj.name} to recruitable list")
        self.character_list.append(character_obj)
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
                encounters.enter_encounter(
                    self.game_session, adventure.ENTRANCE_DOOR_ENCOUNTER_ID
                )
            self.request(_adventure_state(self.game_session))

    def handle_party_done(self):
        self.request("Main")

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

    def handle_main_done(self):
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
        self._combat_return_state = None
        self.accept("f10", self.return_to_test_pages)
        if state == "ChargenP2":
            self._test_chargen_character = self._make_test_character()
        elif state in ("MatteMenu", "Exploration", "Combat"):
            self.game_session = GameSession(self.adventure_party)
            if state in ("Exploration", "Combat"):
                while len(self.adventure_party.members) < 4:
                    character = self._make_test_character()
                    character.name = (
                        f"Test Adventurer {len(self.adventure_party.members) + 1}"
                    )
                    self._complete_test_character(character)
                    armor_name = ("Leather", "Chainmail", "Plate mail")[
                        len(self.adventure_party.members) - 1
                    ]
                    armor = character.inventory.add(
                        Item(armor_name, 0, item_type=ItemType.ARMOR)
                    )
                    equipment_rules.equip_item(
                        character, armor, EquipmentSlot.BODY_ARMOR
                    )
                    self.character_list.append(character)
                    self.adventure_party.members.append(character)
                ensure_textures()
                adventure.apply_choice(self.game_session, adventure.ENTER_ROOM_CHOICE)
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
        if self._test_page_original_state is None:
            self._test_page_original_state = (
                self.character_list,
                self.adventure_party,
                self.game_session,
            )
            (
                self.character_list,
                self.adventure_party,
                self.game_session,
            ) = deepcopy(self._test_page_original_state)
        self._test_page_active = True
        self._ensure_test_page_data()

    def _restore_test_page_session(self):
        if self._test_page_original_state is not None:
            (
                self.character_list,
                self.adventure_party,
                self.game_session,
            ) = self._test_page_original_state
            self._test_page_original_state = None
        self._test_page_active = False
        self._combat_return_state = None
        self._test_chargen_character = None

    def _ensure_test_page_data(self):
        for member in self.adventure_party.members:
            if member not in self.character_list:
                self.character_list.append(member)
        if not self.character_list:
            self.character_list.append(self._make_test_character())
        if not self.adventure_party.members:
            self.adventure_party.members.append(self.character_list[0])
        if not any(
            character not in self.adventure_party.members
            for character in self.character_list
        ):
            reserve_character = self._make_test_character()
            reserve_character.name = "Test Reserve"
            self.character_list.append(reserve_character)
        for character in self.character_list:
            self._complete_test_character(character)
        self.game_session.party = self.adventure_party

    @staticmethod
    def _make_test_character():
        character = Character()
        character.name = "Test Adventurer"
        character.gold = 20
        character.strength = 14
        character.intelligence = 12
        character.wisdom = 12
        character.dexterity = 13
        character.constitution = 14
        character.charisma = 12
        character.char_race = Race.Human
        character.gender = "Female"
        character.char_classes = [PCClass.Fighter]
        character.char_alignment = Alignment.Lawful
        character.level = [1]
        character.exp_factor = [1]
        character.exp_amount = [0]
        character.thaco = 19
        character.attack_values = combat_rules.get_attack_values(character.thaco)
        character.max_hp = 8
        character.hp_fraction = 0
        leveling_rules.update_saving_throws(character)
        character.inventory.add(Item("Dagger", 10, 3, ItemType.WEAPON))
        return character

    @classmethod
    def _complete_test_character(cls, character):
        for attribute, fallback in (
            ("strength", 14),
            ("intelligence", 12),
            ("wisdom", 12),
            ("dexterity", 13),
            ("constitution", 14),
            ("charisma", 12),
        ):
            value = getattr(character, attribute, None)
            if not isinstance(value, (int, float)) or value <= 0:
                setattr(character, attribute, fallback)
        if not getattr(character, "name", None):
            character.name = "Test Adventurer"
        if getattr(character, "char_race", None) is None:
            character.char_race = Race.Human
        if getattr(character, "char_alignment", None) is None:
            character.char_alignment = Alignment.Lawful
        if getattr(character, "gender", None) is None:
            character.gender = "Female"
        if not getattr(character, "char_classes", None):
            character.char_classes = [PCClass.Fighter]
        if not getattr(character, "level", None):
            character.level = [1] * len(character.char_classes)
        while len(character.level) < len(character.char_classes):
            character.level.append(1)
        if not getattr(character, "exp_factor", None):
            character.exp_factor = [1] * len(character.char_classes)
        if not getattr(character, "exp_amount", None):
            character.exp_amount = [0] * len(character.char_classes)
        if not isinstance(getattr(character, "thaco", None), int):
            character.thaco = 19
        try:
            character.attack_values = combat_rules.get_attack_values(character.thaco)
        except KeyError:
            character.thaco = 19
            character.attack_values = combat_rules.get_attack_values(character.thaco)
        if (
            not isinstance(getattr(character, "max_hp", None), (int, float))
            or character.max_hp <= 0
        ):
            character.max_hp = 8
        if not hasattr(character, "hp_fraction"):
            character.hp_fraction = 0
        inventory = getattr(character, "inventory", None)
        if inventory is None or not hasattr(inventory, "add"):
            inventory = Inventory(owner=character)
            character.inventory = inventory
        inventory.owner = character
        if not inventory.items:
            inventory.add(Item("Dagger", 10, 3, ItemType.WEAPON))
        leveling_rules.update_saving_throws(character)

    # state methods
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
        self.main_menu = main_menu_page.MainMenu(
            self.base_window,
            self.ui,
            self.character_list,
            enable_test_pages=ENABLE_TEST_PAGES,
        )
        self.main_menu.party = self.adventure_party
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
        self.exploration_page = exploration_page.ExplorationPage(
            self.base_window,
            self.ui,
            self.game_session,
            scene=adventure.scene_for_session(self.game_session),
        )
        self.exploration_page.display()
        encounter = encounters.ENCOUNTERS.get(self.game_session.active_encounter_id)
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
            encounter = encounters.ENCOUNTERS.get(encounter_id)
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
            lambda: encounters.roll_drama_encounter(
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
        if not encounters.complete_drama_encounter(self.game_session, encounter_id):
            return False
        self._destroy_drama_roll_dialog()
        if self.state == "Exploration" and self.exploration_page is not None:
            self.exploration_page.show_scene(
                adventure.scene_for_session(self.game_session)
            )
        else:
            self.request("MatteMenu")
        return True

    def handle_combat_test_requested(self):
        self._combat_return_state = "Exploration"
        self.request("Combat")

    def exitExploration(self):
        self.ignore("main_menu_requested")
        self.ignore("exploration_choice")
        self.ignore("encounter_started")
        self.ignore("combat_test_requested")
        self.ignore("enter")
        self.ignore("space")
        self.ignore("escape")
        self._destroy_drama_roll_dialog()
        if self.exploration_page is not None:
            self.exploration_page.destroy()
            self.exploration_page = None
        self.ui.clear_gui()

    def enterCombat(self):
        self.accept("combat_done", self.handle_combat_done)
        # This test view only returns to its caller; it does not resolve an authored combat effect.
        self.combat_page = combat_page.CombatPage(
            self.base_window,
            self.ui,
            self.game_session,
            scene=adventure.scene_for_session(self.game_session),
        )
        self.combat_page.display()

    def handle_combat_done(self):
        return_state = self._combat_return_state
        self._combat_return_state = None
        if return_state == "TestPages":
            self.return_to_test_pages()
        else:
            self.request("Exploration")

    def exitCombat(self):
        self.ignore("combat_done")
        if self.combat_page is not None:
            self.combat_page.destroy()
            self.combat_page = None
        self.ui.clear_gui()

    def enterEncounter(self):
        self.accept("main_menu_requested", self.handle_party_done)
        self.accept("matte_menu_choice", self.handle_encounter_choice)
        encounter = encounters.ENCOUNTERS[self.game_session.active_encounter_id]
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
        if encounters.resolve_encounter(self.game_session, choice):
            if (
                self.game_session.pending_treasure is not None
                or self.game_session.pending_shop is not None
            ):
                self.request("TreasureManagement")
                return
            if self.game_session.area_id == adventure.DUNGEON_ENTRANCE_ID:
                encounters.enter_encounter(
                    self.game_session, adventure.ENTRANCE_DOOR_ENCOUNTER_ID
                )
            self.request(_adventure_state(self.game_session))

    def exitEncounter(self):
        self._destroy_drama_roll_dialog()
        self.exitMatteMenu()

    def enterChargen(self):
        self.accept("chargen_continue", self.handle_chargen_continue)
        self.accept("chargen_cancel", self.handle_chargen_cancel)
        self.chargen_screen = chargen_page.Chargen(self.base_window, self.ui)
        self.chargen_screen.display_first_page()

    def exitChargen(self):
        self.ignore("escape")
        self.ignore("chargen_continue")
        self.ignore("chargen_cancel")
        self.ui.clear_gui()

    def enterChargenP2(self):
        character_data = self._test_chargen_character
        if character_data is None:
            character_data = self.chargen_screen.new_char
        self.accept("chargen_done", self.handle_chargen_done)
        self.accept("chargen_cancel", self.handle_chargen_cancel)
        self.chargen_screen = chargen_page.Chargen(
            self.base_window, self.ui, character_data
        )
        self.chargen_screen.display_second_page()

    def exitChargenP2(self):
        self.ignore("escape")
        self.ignore("chargen_done")
        self.ignore("chargen_cancel")
        self.ui.clear_gui()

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
            encounters.enter_encounter(
                self.game_session, adventure.ENTRANCE_DOOR_ENCOUNTER_ID
            )
        self.request(_adventure_state(self.game_session))

    def exitTreasureManagement(self):
        self.ignore("treasure_done")
        self.ignore("escape")
        self.ui.clear_gui()
