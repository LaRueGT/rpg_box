from direct.gui.DirectGui import DGG
from direct.gui.OnscreenImage import OnscreenImage
from direct.showbase.DirectObject import DirectObject
from direct.showbase.MessengerGlobal import messenger
from panda3d.core import NodePath, TextNode, TransparencyAttrib

from model import alignment
from model import pcclass
from model import race
from model.character import Character
from rules import character_creation
from rules import combat_rules, leveling_rules
from direct.task.TaskManagerGlobal import taskMgr
from ui.gui import asset_path, drawing_options
import random

from ui.layout import LayoutLoader, ui_layout_values

class Chargen(DirectObject):
    """Character creation flow and its page-specific widgets.
    gui.py supplies only the shared paper frame;
    this class owns the controls and translates user
    actions into the chargen events consumed by masterFSM.
    """
    FIRST_PAGE_INDENT = .05
    FIRST_PAGE_ROW_SPACING = .075
    DISABLED_TEXT_COLOR = (.6, .6, .6, 1)
    PICKER_TEXT_POS = (1.25, -.32)
    MODEL_CHOICES = ("fighter", "thief", "wizard", "cleric")

    def __init__(self, base, ui, character_obj=None):
        super().__init__()
        self.base = base
        self.ui = ui
        self.label_font = ui.selection_font
        self.new_char = character_obj or Character()
        paper_page = "chargen_2" if character_obj else "chargen_1"
        layout_values = ui_layout_values(ui)
        layout_values.update({
            "paper_texture": asset_path(f"ui/graph_sheet_{paper_page}.png"),
            "initial_ability_text": "Roll Ability Scores\n" + "\n".join(
                f"    {name.title()}: ROLL READY"
                for name in character_creation.ABILITY_NAMES
            ),
            "disabled_text_color": self.DISABLED_TEXT_COLOR,
        })
        self.layout_loader = LayoutLoader(
            self,
            ui,
            values=layout_values,
            handlers={
                "adjust_stat": self.adjust_stat,
                "handle_name_submit": self.handle_name_submit,
            },
        )
        self.widgets = self.layout_loader.load(
            "chargen_second.xml" if character_obj else "chargen_first.xml"
        )
        self.screen_frame = self.widgets["screen_frame"]
        self.button_frame = self.widgets["button_frame"]
        self.roll_button = NodePath()
        self.races = []
        self.race_buttons = []
        self.selected_race = [None]
        self.alignments = []
        self.alignment_buttons = []
        self.selected_alignment = [None]
        self.gender_buttons = []
        self.selected_gender = [None]
        self.class_buttons = []
        self.selected_classes = []
        self.base_stats = {
            ability_name: 0
            for ability_name in character_creation.ABILITY_NAMES
        }

    def display_first_page(self):
        """Build the race, alignment, gender, and class selection page."""
        self.ability_label = self.widgets["ability_label"]
        self.heading_underlines = {}
        self.heading_labels = {}
        self._add_heading_underline(self.screen_frame, self.ability_label, "Roll Ability Scores")
        self.race_list_frame = self.widgets["race_list_frame"]
        self.alignment_frame = self.widgets["alignment_frame"]
        self.gender_frame = self.widgets["gender_frame"]
        self.class_list_frame = self.widgets["class_list_frame"]
        for frame, widget_name, title in (
            (self.race_list_frame, "race_heading", "Choose Race"),
            (self.alignment_frame, "alignment_heading", "Choose Alignment"),
            (self.gender_frame, "gender_heading", "Choose Gender"),
            (self.class_list_frame, "class_heading", "Choose Classes (Max 3)"),
        ):
            heading = self.widgets[widget_name]
            self._add_heading_underline(frame, heading, title)
        self.display_chargen_buttons()
        self.display_race_picker()
        self.display_alignment_picker()
        self.display_gender_picker()
        self.display_class_picker()

    def display_second_page(self):
        """Replace the first page with the ability adjustment page."""
        self.ability_frame = self.widgets["ability_frame"]
        self.modifiers_label = self.widgets["modifiers_label"]
        self.attacks_label = self.widgets["attacks_label"]
        self.hp_label = self.widgets["hp_label"]
        self.base_stats = character_creation.get_base_stats(self.new_char)
        self.stat_value_labels = {}
        self.stat_inc_buttons = {}
        self.stat_dec_buttons = {}
        self.adjustments = {name: 0 for name in character_creation.ABILITY_NAMES}
        self.adjustment_points = 0
        self.points_label = self.widgets["points_label"]
        self.display_adjustment_boxes()
        self.display_model_picker()
        self.display_second_page_buttons()


    def _add_heading_underline(self, parent, heading, text):
        metrics = TextNode("chargen-heading-metrics")
        metrics.setFont(self.label_font)
        metrics.setText(text)
        scale = heading["text_scale"]
        scale_x = scale[0] if isinstance(scale, (tuple, list)) else scale
        scale_z = scale[1] if isinstance(scale, (tuple, list)) else scale
        text_width = metrics.getWidth() * scale_x
        image_width = text_width / (232 / 256) * 1.04
        image_height = image_width * (48 / 256)
        text_pos = heading["text_pos"]
        text_x = heading.getX(parent) + text_pos[0]
        text_z = heading.getZ(parent) + text_pos[1]
        variant = random.randint(1, 5)
        underline = OnscreenImage(
            parent=parent,
            image=asset_path(f"ui/hand_underline_{variant}.png"),
            pos=(text_x + image_width * (0.5 - 12 / 256), 0,
                 text_z - scale_z * .45),
            scale=(image_width / 2, 1, image_height / 2),
        )
        underline.setTransparency(TransparencyAttrib.MAlpha)
        self.heading_underlines[text] = underline
        self.heading_labels[text] = heading


    def handle_roll_button(self):
        print("roll button pressed")
        self.roll_button['state'] = DGG.DISABLED
        self.base_stats = character_creation.roll_base_stats()
        character_creation.apply_base_stats(self.new_char, self.base_stats)
        self.update_ability_label()
        for race_index in range(len(self.races)):
            if race.meets_requirements(self.races[race_index], self.new_char.strength, self.new_char.intelligence, self.new_char.wisdom, self.new_char.dexterity, self.new_char.constitution, self.new_char.charisma):
                self.race_buttons[race_index]['state'] = DGG.NORMAL
        for btn in self.alignment_buttons:
            btn['state'] = DGG.NORMAL
        for btn in self.gender_buttons:
            btn['state'] = DGG.NORMAL

    def update_ability_label(self):
        lines = character_creation.build_ability_score_lines(
            self.new_char,
            self.base_stats,
        )
        self.ability_label['text'] = "\n".join(
            [lines[0], *(f"    {line}" for line in lines[1:])]
        )

    def update_class_buttons(self):
        #Enables or disables class buttons based on requirements and the 3-selection limit
        if self.new_char.char_race is None or self.new_char.char_alignment is None:
            for btn in self.class_buttons:
                btn['state'] = DGG.DISABLED
            return
        num_selected = len(self.selected_classes)
        for btn in self.class_buttons:
            cls = btn['extraArgs'][0]
            meets = pcclass.meets_requirements(
                cls, self.new_char.char_race, self.new_char.char_alignment,
                self.new_char.strength, self.new_char.intelligence, self.new_char.wisdom,
                self.new_char.dexterity, self.new_char.constitution, self.new_char.charisma
            )
            # Calculate prime requisite factor and determine color
            factor = pcclass.prime_requisite_factor(
                cls, self.new_char.strength, self.new_char.dexterity, self.new_char.constitution,
                self.new_char.intelligence, self.new_char.wisdom, self.new_char.charisma
            )
            # color mapping: dark red, red, black, green, blue
            if factor <= 0.8:
                color = (0.5, 0, 0, 1)
            elif factor <= 0.9:
                color = (1, 0, 0, 1)
            elif factor >= 1.1:
                color = (0, 0, 1, 1)
            elif factor >= 1.05:
                color = (0, 0.5, 0, 1)
            else:
                color = (0, 0, 0, 1)
            btn['text_fg'] = color
            if not meets:
                btn['state'] = DGG.DISABLED
                btn['text_fg'] = self.DISABLED_TEXT_COLOR
            elif num_selected >= 3 and cls not in self.selected_classes:
                btn['state'] = DGG.DISABLED
                btn['text_fg'] = self.DISABLED_TEXT_COLOR
            else:
                btn['state'] = DGG.NORMAL
                btn['text_fg'] = color

    def handle_race_button(self, race_index):
        new_race = self.races[race_index]
        if self.new_char.char_race == new_race:
            return
        self.new_char.char_race = self.races[race_index]
        print(f"Selected race: {self.new_char.char_race.name}")
        # Apply modifiers from base stats
        mods = race.get_stat_mods(new_race)
        character_creation.apply_race_modifiers(
            self.new_char,
            self.base_stats,
            mods,
        )
        self.update_ability_label()
        self.update_class_buttons()
        # Clear existing class selections
        self.selected_classes = []
        for btn in self.class_buttons:
            btn["indicatorValue"] = 0
            btn.setIndicatorValue()
        self.update_class_buttons()

    def handle_alignment_button(self, align_index):
        if self.new_char.char_alignment == self.alignments[align_index]:
            return
        self.new_char.char_alignment = self.alignments[align_index]
        print(f"Selected alignemnt: {self.new_char.char_alignment.name}")
        self.update_class_buttons()
        # Clear existing class selections
        self.selected_classes = []
        for btn in self.class_buttons:
            btn['indicatorValue'] = 0
            btn.setIndicatorValue()
        self.update_class_buttons()

    def handle_gender_button(self, gender):
        self.new_char.gender = gender
        print(f"Selected gender: {gender}")

    def handle_class_button(self, status, pc_class):
        if status:
            if pc_class not in self.selected_classes:
                self.selected_classes.append(pc_class)
        else:
            if pc_class in self.selected_classes:
                self.selected_classes.remove(pc_class)
        self.selected_classes.sort(key=lambda c: str(c))
        print(f"Selected classes: {[str(c) for c in self.selected_classes]}")
        self.new_char.char_classes = self.selected_classes
        # Character levels are stored per class.  A new character starts at
        # level 1 in every selected class, rather than only in the default
        # single-class slot created by Character.
        self.new_char.level = [1] * len(self.selected_classes)
        leveling_rules.update_saving_throws(self.new_char)
        # Update experience factors for all selected classes
        self.new_char.exp_factor = character_creation.calculate_exp_factors(
            self.new_char,
            self.selected_classes,
        )
        print(f"XP Factors: {[str(c) for c in self.new_char.exp_factor]}")
        self.update_class_buttons()

    def handle_first_page_next(self):
        print("Next button pressed")
        messenger.send("chargen_continue")

    def handle_cancel_button(self):
        print("cancel button pressed")
        messenger.send("chargen_cancel")

    def display_chargen_buttons(self):
        self.roll_button = self._add_action_button(
            "roll_stats", "Roll Stats", self.handle_roll_button, self.ui.BUTTON,
            action_color=(0, 0, 0, 1),
        )
        self._add_action_button(
            "first_page_next", "Next", self.handle_first_page_next, 0.07,
        )
        self._add_action_button(
            "first_page_cancel", "Cancel", self.handle_cancel_button, 0.07,
        )

    def display_race_picker(self):
        self.race_buttons = []
        for race_index, race_option in enumerate(race.Race):
            self.races.append(race_option)
            btn = self._picker_button(
                "radio_picker", f"race_{race_index}", self.race_list_frame,
                str(race_option), (self.FIRST_PAGE_INDENT, 0,
                                   -0.05 - race_index * self.FIRST_PAGE_ROW_SPACING),
                (0, 5, -.45, .45), self.handle_race_button, [race_index],
                variable=self.selected_race, value=[race_option.value],
                others=self.race_buttons, drawing_kind="radio",
            )
            self.race_buttons.append(btn)

    def display_alignment_picker(self):
        alignments = [alignment.Alignment.Lawful, alignment.Alignment.Neutral, alignment.Alignment.Chaotic]
        self.alignment_buttons = []
        for align_index, align_name in enumerate(alignments):
            self.alignments.append(align_name)
            btn = self._picker_button(
                "radio_picker", f"alignment_{align_index}", self.alignment_frame,
                str(align_name), (self.FIRST_PAGE_INDENT, 0,
                                  -0.05 - align_index * self.FIRST_PAGE_ROW_SPACING),
                (0, 4.5, -.45, .45), self.handle_alignment_button, [align_index],
                variable=self.selected_alignment, value=[align_name],
                others=self.alignment_buttons, drawing_kind="radio",
            )
            self.alignment_buttons.append(btn)

    def display_gender_picker(self):
        genders = ["Male", "Female"]
        self.gender_buttons = []
        for g_index, g_name in enumerate(genders):
            btn = self._picker_button(
                "radio_picker", f"gender_{g_index}", self.gender_frame,
                g_name, (self.FIRST_PAGE_INDENT, 0,
                         -0.05 - g_index * self.FIRST_PAGE_ROW_SPACING),
                (0, 4.5, -.45, .45), self.handle_gender_button, [g_name],
                variable=self.selected_gender, value=[g_name],
                others=self.gender_buttons, drawing_kind="radio",
            )
            self.gender_buttons.append(btn)

    def display_class_picker(self):
        self.class_buttons = []
        for class_index, class_option in enumerate(pcclass.PCClass):
            btn = self._picker_button(
                "class_picker", f"class_{class_index}", self.class_list_frame,
                str(class_option), (self.FIRST_PAGE_INDENT, 0,
                                    -0.05 - class_index * self.FIRST_PAGE_ROW_SPACING),
                (0, 6.5, -.45, .45), self.handle_class_button, [class_option],
                drawing_kind="box",
            )
            self.class_buttons.append(btn)

    def _picker_button(self, template_name, instance_name, parent, text, pos,
                       frame_size, command, args, variable=None, value=None,
                       others=None, drawing_kind="radio", state=None):
        values = {
            "picker_parent": parent,
            "picker_text": text,
            "picker_pos": pos,
            "picker_frame_size": frame_size,
            "picker_text_pos": self.PICKER_TEXT_POS,
            "picker_variable": variable,
            "picker_value": value,
            "picker_others": others,
            "picker_command": command,
            "picker_args": args,
            "picker_state": DGG.DISABLED if state is None else state,
            "box_image": drawing_options(drawing_kind)["boxImage"],
        }
        widgets = self.layout_loader.instantiate_template(
            template_name, instance_name, values=values,
        )
        button = widgets[f"{instance_name}.button"]
        if template_name == "radio_picker":
            button.setOthers(others)
        return button

    # --- second chargen stage -------------------------------------------------
    def display_model_picker(self):
        self.selected_model = [getattr(self.new_char, 'model', 'fighter')]
        self.model_buttons = []
        for index, choice in enumerate(self.MODEL_CHOICES):
            button = self._picker_button(
                "radio_picker", f"model_{index}", self.screen_frame,
                choice.title(),
                (.17 + (index % 2) * .46, 0, -.41 - (index // 2) * .075),
                (0, 4.5, -.45, .45), self.handle_model_button, [choice],
                variable=self.selected_model, value=[choice],
                others=self.model_buttons, state=DGG.NORMAL, drawing_kind="radio",
            )
            self.model_buttons.append(button)

    def handle_model_button(self, choice):
        self.new_char.model = choice

    def display_adjustment_boxes(self):
        for index, stat in enumerate(self.base_stats):
            z_pos = -0.15 - index * 0.12
            instance_name = f"stat_{index}"
            row_widgets = self.layout_loader.instantiate_template(
                "stat_row", instance_name,
                values={
                    "stat_name": stat,
                    "stat_value": str(self.base_stats[stat]),
                    "stat_pos": (0, 0, z_pos),
                    "decrement_pos": (.38, 0, z_pos + .015),
                    "value_pos": (.52, 0, z_pos),
                    "increment_pos": (.68, 0, z_pos + .015),
                    "decrement_args": [stat, -1],
                    "increment_args": [stat, 1],
                },
            )
            self.stat_dec_buttons[stat] = row_widgets[f"{instance_name}.decrement"]
            self.stat_value_labels[stat] = row_widgets[f"{instance_name}.value"]
            self.stat_inc_buttons[stat] = row_widgets[f"{instance_name}.increment"]
        self.refresh_ui()

    def adjust_stat(self, stat_name, delta):
        current = self.base_stats[stat_name] + self.adjustments[stat_name]
        if delta > 0:
            if self.adjustment_points <= 0 or current >= 18:
                return
            self.adjustments[stat_name] += 2 if self.adjustments[stat_name] < 0 else 1
            self.adjustment_points -= 1
        elif current - 2 >= 9 and pcclass.can_reduce(self.new_char.char_classes, stat_name.lower()):
            if stat_name.lower() not in {"dexterity", "constitution", "charisma"}:
                self.adjustments[stat_name] -= 2
                self.adjustment_points += 1
        self.stat_value_labels[stat_name]['text'] = str(self.base_stats[stat_name] + self.adjustments[stat_name])
        taskMgr.remove("refresh_chargen_ui")
        taskMgr.doMethodLater(.05, self._deferred_refresh, "refresh_chargen_ui")

    def _deferred_refresh(self, task):
        self.refresh_ui()
        return task.done

    def refresh_ui(self):
        self.points_label['text'] = f"Points Available: {self.adjustment_points}"
        for stat in self.base_stats:
            value = self.base_stats[stat] + self.adjustments[stat]
            inc, dec = self.stat_inc_buttons[stat], self.stat_dec_buttons[stat]
            inc['state'] = DGG.NORMAL if self.adjustment_points and value < 18 else DGG.DISABLED
            can_reduce = (value - 2 >= 9 and stat.lower() not in {"dexterity", "constitution", "charisma"}
                          and pcclass.can_reduce(self.new_char.char_classes, stat.lower()))
            dec['state'] = DGG.NORMAL if can_reduce else DGG.DISABLED
            if not any(pcclass.is_prime_requisite(c, stat.lower()) for c in self.new_char.char_classes):
                inc['state'] = DGG.DISABLED
        if getattr(self, 'done_button', None):
            self.done_button['state'] = DGG.NORMAL if self.adjustment_points == 0 else DGG.DISABLED

    def display_second_page_buttons(self):
        self.done_button = self._add_action_button(
            "done", "[N] Next", self.handle_next_button, self.ui.BUTTON,
        )
        self.reset_button = self._add_action_button(
            "reset", "[R] Reset", self.handle_reset_button, self.ui.BUTTON,
        )
        self._add_action_button(
            "cancel", "[C] Cancel", self.handle_cancel_button, self.ui.BUTTON,
        )
        self.refresh_ui()

    def _add_action_button(self, instance_name, text, command, scale, action_color=None):
        widgets = self.layout_loader.instantiate_template(
            "action_button", instance_name,
            values={
                "action_text": text,
                "action_scale": scale,
                "action_command": command,
                "action_args": [],
                "action_color": action_color or self.ui.INK,
                "disabled_text_color": self.DISABLED_TEXT_COLOR,
            },
        )
        return widgets[f"{instance_name}.button"]

    def handle_reset_button(self):
        self.adjustment_points = 0
        self.adjustments = {name: 0 for name in self.adjustments}
        for stat, label in self.stat_value_labels.items():
            label['text'] = str(self.base_stats[stat])
        self.refresh_ui()

    def handle_next_button(self):
        current = self.done_button['text']
        current = current[0] if isinstance(current, tuple) else current
        current = current.split("] ", 1)[-1]
        if current == "Next":
            self.calculate_modifiers()
            self.display_attack_values()
            for button in (*self.stat_inc_buttons.values(), *self.stat_dec_buttons.values()):
                button['state'] = DGG.DISABLED
            self.reset_button['state'] = DGG.DISABLED
            self.done_button['text'] = "Roll HP"
            self.done_button['state'] = DGG.NORMAL
        else:
            leveling_rules.roll_hp_for_character(self.new_char)
            self.hp_label['text'] = f"HP: {self.new_char.max_hp}"
            self.done_button['state'] = DGG.DISABLED
            self.reveal_name_entry()

    def calculate_modifiers(self):
        character_creation.apply_ability_adjustments(self.new_char, self.base_stats, self.adjustments)
        self.modifiers_label['text'] = "\n".join(character_creation.build_modifier_lines(self.new_char))

    def display_attack_values(self):
        attacks = combat_rules.get_attack_values(self.new_char.thaco)
        keys = sorted(attacks)
        self.attacks_label['text'] = ("Attack Values (Target AC: Roll Needed)\nAC:  "
            + ''.join(f"{key:4}" for key in keys) + "\nRoll:"
            + ''.join(f"{attacks[key]:4}" for key in keys))

    def reveal_name_entry(self):
        instance_name = "name_entry_row"
        self.layout_loader.instantiate_template(
            "name_entry_row", instance_name,
            values={"entry_image": asset_path(f"ui/hand_underline_{random.randint(1, 5)}.png")},
        )
        self.name_entry = self.layout_loader.widgets[f"{instance_name}.name_entry"]
        self.name_entry.setTransparency(TransparencyAttrib.MAlpha)

    def handle_name_submit(self, submitted_text=None):
        name = submitted_text if submitted_text is not None else self.name_entry.get()
        if name and name.strip():
            self.new_char.name = name.strip()
            messenger.send("chargen_done", [self.new_char])
