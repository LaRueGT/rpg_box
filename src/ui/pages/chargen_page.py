from direct.gui.DirectGui import DGG
from direct.gui.OnscreenImage import OnscreenImage
from direct.showbase.DirectObject import DirectObject
from direct.showbase.MessengerGlobal import messenger
from direct.task.TaskManagerGlobal import taskMgr
from panda3d.core import NodePath, TextNode, TransparencyAttrib

from protocol import requests
from protocol.views import CreationStage
from ui import variants
from ui.gui import asset_path, drawing_options
from ui.layout import LayoutLoader, ui_layout_values
from ui.pages.paper_page import PaperPage


def _state(enabled):
    return DGG.NORMAL if enabled else DGG.DISABLED


def _selected(options):
    return next((option.value for option in options if option.selected), None)


def _factor_color(factor):
    # color mapping: dark red, red, black, green, blue
    if factor <= 0.8:
        return (0.5, 0, 0, 1)
    if factor <= 0.9:
        return (1, 0, 0, 1)
    if factor >= 1.1:
        return (0, 0, 1, 1)
    if factor >= 1.05:
        return (0, 0.5, 0, 1)
    return (0, 0, 0, 1)


class Chargen(PaperPage, DirectObject):
    """Character creation pages for the draft the server holds.

    The first page starts a new draft; the second continues the current one.
    """
    FIRST_PAGE_INDENT = .05
    FIRST_PAGE_ROW_SPACING = .075
    DISABLED_TEXT_COLOR = (.6, .6, .6, 1)
    PICKER_TEXT_POS = (1.25, -.32)

    def __init__(self, base, ui, client, second_page=False):
        super().__init__()
        self.base = base
        self.ui = ui
        self.client = client
        self.label_font = ui.selection_font
        request = requests.GetCreation() if second_page else requests.StartCreation()
        self.draft = client.send(request).creation
        if self.draft is None:
            raise ValueError("No character is being created")
        paper_page = "chargen_2" if second_page else "chargen_1"
        layout_values = ui_layout_values(ui)
        layout_values.update(self.paper_layout_values(ui))
        layout_values.update({
            "base_window": base,
            "paper_texture": asset_path(f"ui/graph_sheet_{paper_page}.png"),
            "initial_ability_text": "Roll Ability Scores\n" + "\n".join(
                f"    {ability.name}: ROLL READY" for ability in self.draft.abilities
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
                "handle_roll_button": self.handle_roll_button,
                "handle_first_page_next": self.handle_first_page_next,
                "handle_cancel_button": self.handle_cancel_button,
                "handle_next_button": self.handle_next_button,
                "handle_reset_button": self.handle_reset_button,
            },
        )
        self.widgets = self.layout_loader.load(
            "chargen_second.xml" if second_page else "chargen_first.xml"
        )
        self.screen_frame = self.widgets["screen_frame"]
        self.button_frame = self.widgets["button_frame"]
        self.setup_paper_chrome(self.screen_frame, selectable=False)
        self.roll_button = NodePath()
        self.race_buttons = []
        self.selected_race = [None]
        self.alignment_buttons = []
        self.selected_alignment = [None]
        self.gender_buttons = []
        self.selected_gender = [None]
        self.class_buttons = []

    def destroy(self):
        """Release chargen bindings and the shared debug listener."""
        taskMgr.remove("refresh_chargen_ui")
        self.ignoreAll()
        self.destroy_paper_chrome()

    def _send(self, request):
        """Send a creation step and keep the draft the server returns."""
        response = self.client.send(request)
        if response.creation is not None:
            self.draft = response.creation
        return response.accepted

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
        self.roll_button = self.widgets["roll_stats_button"]
        self.next_button = self.widgets["next_button"]
        self._radio_group("race", self.draft.races, self.race_buttons,
                          self.race_list_frame, 5, requests.ChooseRace, self.selected_race)
        self._radio_group("alignment", self.draft.alignments, self.alignment_buttons,
                          self.alignment_frame, 4.5, requests.ChooseAlignment,
                          self.selected_alignment)
        self._radio_group("gender", self.draft.genders, self.gender_buttons,
                          self.gender_frame, 4.5, requests.ChooseGender, self.selected_gender)
        for index, option in enumerate(self.draft.classes):
            self.class_buttons.append(self._picker_button(
                "class_picker", f"class_{index}", self.class_list_frame,
                option.label, self._row(index), (0, 6.5, -.45, .45),
                self.handle_class_button, [option.value], drawing_kind="box",
            ))
        self._refresh_first_page()

    def _row(self, index):
        return (self.FIRST_PAGE_INDENT, 0, -0.05 - index * self.FIRST_PAGE_ROW_SPACING)

    def _radio_group(self, prefix, options, buttons, frame, width, kind, variable):
        for index, option in enumerate(options):
            buttons.append(self._picker_button(
                "radio_picker", f"{prefix}_{index}", frame,
                option.label, self._row(index), (0, width, -.45, .45),
                self.handle_choice, [kind, option.value],
                variable=variable, value=[option.value],
                others=buttons, drawing_kind="radio",
            ))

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
        variant = variants.variant_number(5)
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
        if self._send(requests.RollAbilities()):
            self._refresh_first_page()

    def handle_choice(self, kind, value):
        self._send(kind(value))
        self._refresh_first_page()

    def handle_class_button(self, status, pc_class):
        self._send(requests.SetClass(pc_class, bool(status)))
        self._refresh_first_page()

    def _refresh_first_page(self):
        draft = self.draft
        self.roll_button['state'] = _state(not draft.rolled)
        self.next_button['state'] = _state(draft.can_continue)
        if draft.rolled:
            self.update_ability_label()
        for buttons, options in (
            (self.race_buttons, draft.races),
            (self.alignment_buttons, draft.alignments),
            (self.gender_buttons, draft.genders),
        ):
            for button, option in zip(buttons, options):
                button['state'] = _state(option.enabled)
        for button, option in zip(self.class_buttons, draft.classes):
            if bool(button["indicatorValue"]) != option.selected:
                button["indicatorValue"] = int(option.selected)
                button.setIndicatorValue()
            button['state'] = _state(option.enabled)
            if option.exp_factor is not None:
                button['text_fg'] = (
                    _factor_color(option.exp_factor) if option.enabled
                    else self.DISABLED_TEXT_COLOR
                )

    def update_ability_label(self):
        lines = ["Roll Ability Scores"]
        for ability in self.draft.abilities:
            score = str(ability.score)
            if ability.score > ability.rolled:
                score = f"\1green\1{score}\2"
            elif ability.score < ability.rolled:
                score = f"\1red\1{score}\2"
            lines.append(f"    {ability.name}: {score}")
        self.ability_label['text'] = "\n".join(lines)

    def handle_first_page_next(self):
        if self._send(requests.ConfirmChoices()):
            messenger.send("chargen_continue")

    def handle_cancel_button(self):
        taskMgr.remove("refresh_chargen_ui")
        self.client.send(requests.CancelCreation())
        messenger.send("chargen_cancel")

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
    def display_second_page(self):
        """Build the ability adjustment page."""
        self.ability_frame = self.widgets["ability_frame"]
        self.modifiers_label = self.widgets["modifiers_label"]
        self.attacks_label = self.widgets["attacks_label"]
        self.hp_label = self.widgets["hp_label"]
        self.points_label = self.widgets["points_label"]
        self.done_button = self.widgets["done_button"]
        self.reset_button = self.widgets["reset_button"]
        self.name_entry = None
        self.stat_value_labels = {}
        self.stat_inc_buttons = {}
        self.stat_dec_buttons = {}
        self.display_adjustment_boxes()
        self.display_model_picker()
        self.refresh_ui()

    def display_model_picker(self):
        self.selected_model = [_selected(self.draft.models)]
        self.model_buttons = []
        for index, option in enumerate(self.draft.models):
            button = self._picker_button(
                "radio_picker", f"model_{index}", self.screen_frame,
                option.label,
                (.17 + (index % 2) * .46, 0, -.41 - (index // 2) * .075),
                (0, 4.5, -.45, .45), self.handle_model_button, [option.value],
                variable=self.selected_model, value=[option.value],
                others=self.model_buttons, state=DGG.NORMAL, drawing_kind="radio",
            )
            self.model_buttons.append(button)

    def handle_model_button(self, choice):
        self._send(requests.ChooseModel(choice))

    def display_adjustment_boxes(self):
        for index, ability in enumerate(self.draft.abilities):
            stat = ability.name
            z_pos = -0.15 - index * 0.12
            instance_name = f"stat_{index}"
            row_widgets = self.layout_loader.instantiate_template(
                "stat_row", instance_name,
                values={
                    "stat_name": stat,
                    "stat_value": str(ability.score),
                    "stat_pos": (0, 0, z_pos),
                    "decrement_pos": (.38, 0, z_pos + .015),
                    "value_pos": (.52, 0, z_pos),
                    "increment_pos": (.68, 0, z_pos + .015),
                    "decrement_args": [stat, "down"],
                    "increment_args": [stat, "up"],
                },
            )
            self.stat_dec_buttons[stat] = row_widgets[f"{instance_name}.decrement"]
            self.stat_value_labels[stat] = row_widgets[f"{instance_name}.value"]
            self.stat_inc_buttons[stat] = row_widgets[f"{instance_name}.increment"]

    def adjust_stat(self, stat_name, direction):
        if not self._send(requests.AdjustAbility(stat_name, direction)):
            return
        self._show_scores()
        # Disabling a button inside its own click handler upsets DirectGUI.
        taskMgr.remove("refresh_chargen_ui")
        taskMgr.doMethodLater(.05, self._deferred_refresh, "refresh_chargen_ui")

    def _deferred_refresh(self, task):
        self.refresh_ui()
        return task.done

    def _show_scores(self):
        for ability in self.draft.abilities:
            self.stat_value_labels[ability.name]['text'] = str(ability.score)

    def refresh_ui(self):
        draft = self.draft
        adjusting = draft.stage is CreationStage.ADJUST
        named = draft.stage is CreationStage.NAME
        self.points_label['text'] = f"Points Available: {draft.points}"
        self._show_scores()
        for ability in draft.abilities:
            self.stat_inc_buttons[ability.name]['state'] = _state(ability.can_raise)
            self.stat_dec_buttons[ability.name]['state'] = _state(ability.can_lower)
        self.reset_button['state'] = _state(adjusting)
        if not adjusting:
            self.display_modifiers()
            self.display_attack_values()
            self.done_button['text'] = "Roll HP"
        self.done_button['state'] = _state(draft.can_continue and not named)
        if named:
            self.hp_label['text'] = f"HP: {draft.max_hp}"
            if self.name_entry is None:
                self.reveal_name_entry()

    def handle_reset_button(self):
        if self._send(requests.ResetAdjustments()):
            self.refresh_ui()

    def handle_next_button(self):
        taskMgr.remove("refresh_chargen_ui")
        if self.draft.stage is CreationStage.ADJUST:
            self._send(requests.ConfirmAdjustments())
        elif self.draft.stage is CreationStage.ROLL_HP:
            self._send(requests.RollHitPoints())
        self.refresh_ui()

    def display_modifiers(self):
        lines = ["Ability Score Modifiers"]
        for ability in self.draft.abilities:
            sign = "+" if ability.modifier > 0 else ""
            lines.append(f"{ability.name}: {sign}{ability.modifier}")
        self.modifiers_label['text'] = "\n".join(lines)

    def display_attack_values(self):
        attacks = self.draft.attack_values
        self.attacks_label['text'] = ("Attack Values (Target AC: Roll Needed)\nAC:  "
            + ''.join(f"{ac:4}" for ac, _ in attacks) + "\nRoll:"
            + ''.join(f"{needed:4}" for _, needed in attacks))

    def reveal_name_entry(self):
        instance_name = "name_entry_row"
        self.layout_loader.instantiate_template(
            "name_entry_row", instance_name,
            values={"entry_image": asset_path(f"ui/hand_underline_{variants.variant_number(5)}.png")},
        )
        self.name_label = self.layout_loader.widgets[f"{instance_name}.name_label"]
        self.name_entry = self.layout_loader.widgets[f"{instance_name}.name_entry"]
        self.name_entry.setTransparency(TransparencyAttrib.MAlpha)

    def handle_name_submit(self, submitted_text=None):
        name = submitted_text if submitted_text is not None else self.name_entry.get()
        if not name or not name.strip():
            return
        response = self.client.send(requests.FinishCreation(name))
        if response.accepted:
            messenger.send("chargen_done")
        else:
            self.name_label['text'] = response.error + " "
