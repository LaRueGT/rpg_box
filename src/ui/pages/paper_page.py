"""Shared paper-page chrome: a left sheet, party panel, and debug console."""

import math
import textwrap

from panda3d.core import TextNode

from ui.gui import content_bounds, screen_margin


class PaperPage:
    """Place a SAFE-sized sheet on the 1% content box with a right-hand column."""

    PAPER_SAFE = (-1.27, 1.27, -0.90, 0.90)
    MIN_SIDE_WIDTH = 0.70
    GOLDEN_MAJOR = (math.sqrt(5) - 1) / 2
    CANVAS_TOP = 0.42
    CANVAS_TEXT_Z = 0.35
    CANVAS_LINE = 0.065
    PARTY_SELECTABLE = False

    @classmethod
    def layout_for_aspect(cls, aspect):
        """Return paper, party, and debug bounds for the current aspect ratio."""
        aspect = float(aspect)
        left, right, bottom, top = content_bounds(aspect)
        margin = screen_margin(aspect)
        paper_safe_width = cls.PAPER_SAFE[1] - cls.PAPER_SAFE[0]
        paper_safe_height = cls.PAPER_SAFE[3] - cls.PAPER_SAFE[2]
        content_width = right - left
        content_height = top - bottom
        available_paper_width = max(
            0.8, content_width - margin - cls.MIN_SIDE_WIDTH
        )
        scale = min(
            content_height / paper_safe_height,
            available_paper_width / paper_safe_width,
        )
        paper_width = paper_safe_width * scale
        paper_height = paper_safe_height * scale
        paper_bounds = (left, left + paper_width, top - paper_height, top)
        side_left = paper_bounds[1] + margin
        inner_height = max(0.2, content_height - margin)
        party_height = inner_height * cls.GOLDEN_MAJOR
        party_bottom = top - party_height
        debug_top = party_bottom - margin
        party_bounds = (side_left, right, party_bottom, top)
        debug_bounds = (side_left, right, bottom, debug_top)
        pad = min(0.06, (right - side_left) * 0.08)
        return {
            "paper_bounds": paper_bounds,
            "paper_scale": scale,
            "paper_pos": (
                (paper_bounds[0] + paper_bounds[1]) / 2,
                0,
                (paper_bounds[2] + paper_bounds[3]) / 2,
            ),
            "party_bounds": party_bounds,
            "party_text_pos": (party_bounds[0] + 0.04, 0, party_bounds[3] - 0.06),
            "party_heading_pos": (
                party_bounds[0] + 0.04,
                0,
                party_bounds[3] - 0.06,
            ),
            "party_hp_heading_pos": (
                party_bounds[1] - 0.04,
                0,
                party_bounds[3] - 0.06,
            ),
            "party_width": max(12, int((party_bounds[1] - party_bounds[0] - 0.08) * 22)),
            "debug_bounds": debug_bounds,
            "debug_canvas_size": (
                debug_bounds[0] + pad,
                debug_bounds[1] - pad,
                -0.50,
                cls.CANVAS_TOP,
            ),
            "debug_width": max(12, int((debug_bounds[1] - debug_bounds[0] - 2 * pad) * 22)),
        }

    def paper_layout_values(self, ui):
        layout = self.layout_for_aspect(ui.screen_bounds[1])
        self.paper_bounds = layout["paper_bounds"]
        self.party_bounds = layout["party_bounds"]
        self.debug_bounds = layout["debug_bounds"]
        self.debug_width = layout["debug_width"]
        return layout

    def setup_paper_chrome(self, paper_frame, selectable=None):
        """Attach the shared party and debug panels and place the paper sheet."""
        self.paper_frame = paper_frame
        self.party_selectable = (
            self.PARTY_SELECTABLE if selectable is None else bool(selectable)
        )
        self.party_labels = []
        self.party_hp_labels = []
        self._party_instances = []
        self._party_revision = 0
        self.selected_member_index = getattr(self, "selected_member_index", 0)
        self.debug_label = None
        self._debug_instance = None
        self._debug_revision = 0
        if not hasattr(self.layout_loader, "append_layout"):
            self.party_frame = None
            self.party_label = None
            self.party_content = None
            self.debug_frame = None
            return
        self.layout_loader.append_layout("paper_page.xml")
        self.widgets.update(self.layout_loader.widgets)
        self.party_frame = self.widgets["party_frame"]
        self.party_label = self.widgets["party_label"]
        self.party_content = self.widgets["party_content"]
        self.debug_frame = self.widgets["debug_frame"]
        if self.party_selectable:
            self.party_label.hide()
        else:
            self.party_content.hide()
        self._place_paper()
        self._refresh_party_panel()
        self._refresh_debug_panel()
        if hasattr(self.ui, "add_debug_listener"):
            self.ui.add_debug_listener(self._append_debug_message)
        if self.party_selectable:
            self.accept("arrow_up", self._select_paper_member, [-1])
            self.accept("arrow_down", self._select_paper_member, [1])

    def _place_paper(self):
        layout = self.layout_for_aspect(self.ui.screen_bounds[1])
        self.paper_frame.setScale(layout["paper_scale"], 1, layout["paper_scale"])
        self.paper_frame.setPos(*layout["paper_pos"])

    def paper_party_members(self):
        """Return the members shown in the party panel."""
        return list(getattr(self.client.state, "party", ()) or ())

    def _summary_party_text(self):
        heading = "{:<16}{:>4}{:>6}".format("Name", "AC", "HP")
        members = "\n".join(
            "{:<16}{:>4}{:>6}".format(
                (getattr(member, "name", None) or "Unnamed")[:16],
                "-" if getattr(member, "armor_class", None) is None
                else member.armor_class,
                getattr(member, "current_hp", "-"),
            )
            for member in self.paper_party_members()
        )
        party_text = "Party Members\n\n" + heading
        return party_text + ("\n" + members if members else "\n(None selected)")

    def _refresh_party_panel(self):
        if self.party_frame is None:
            return
        if not self.party_selectable:
            self.party_label["text"] = self._summary_party_text()
            return
        for label in self.party_labels + self.party_hp_labels:
            self.party_content.unregister_content_widget(label)
            label.destroy()
        for instance_name in self._party_instances:
            self.layout_loader.forget_instance(instance_name)
        self._party_instances.clear()
        self.party_labels.clear()
        self.party_hp_labels.clear()
        self._party_revision += 1
        members = self.paper_party_members()
        self.selected_member_index = min(
            self.selected_member_index, max(0, len(members) - 1)
        )
        heading = self.widgets["party_heading"]
        hp_heading = self.widgets["hp_heading"]
        row_top = heading.getZ() - 0.10
        for index, member in enumerate(members):
            ac = "-" if getattr(member, "armor_class", None) is None else member.armor_class
            selected = index == self.selected_member_index
            name_instance = f"party_{self._party_revision}_{index}_name"
            command = self._choose_paper_member if self.party_selectable else None
            label = self._build_paper_template(
                "party_text",
                name_instance,
                {
                    "party_content": self.party_content,
                    "party_text": (
                        f"{getattr(member, 'name', None) or 'Unnamed':<18.18} {ac:>3}"
                    ),
                    "party_pos": (heading.getX(), 0, row_top - index * 0.06),
                    "party_align": TextNode.ALeft,
                    "party_color": (1, 1, 1, 1) if selected else self.ui.PAPER,
                    "party_command": command,
                    "party_args": [index],
                },
            )
            self._party_instances.append(name_instance)
            if selected:
                label["text_shadow"] = (1, 1, 1, 1)
                label.component("text0").textNode.setShadow(0.04, 0)
            self.party_labels.append(label)
            hp_color = (1, 1, 1, 1) if selected else self.ui.PAPER
            max_hp = getattr(member, "max_hp", 0) or 0
            current_hp = getattr(member, "current_hp", 0) or 0
            wounded = max_hp > 0 and current_hp * 2 <= max_hp
            if wounded:
                hp_color = (
                    (1, 0, 0, 1) if current_hp * 4 <= max_hp else (1, 1, 0, 1)
                )
            hp_instance = f"party_{self._party_revision}_{index}_hp"
            hp_label = self._build_paper_template(
                "party_text",
                hp_instance,
                {
                    "party_content": self.party_content,
                    "party_text": str(current_hp if hasattr(member, "current_hp") else "-"),
                    "party_pos": (hp_heading.getX(), 0, row_top - index * 0.06),
                    "party_align": TextNode.ARight,
                    "party_color": hp_color,
                    "party_command": command,
                    "party_args": [index],
                },
            )
            self._party_instances.append(hp_instance)
            if wounded:
                hp_label["text_shadow"] = hp_color
                hp_label.component("text0").textNode.setShadow(0.04, 0)
            self.party_hp_labels.append(hp_label)
        if not members:
            instance_name = f"party_{self._party_revision}_empty"
            self.party_labels.append(
                self._build_paper_template(
                    "party_text",
                    instance_name,
                    {
                        "party_content": self.party_content,
                        "party_text": "(no party)",
                        "party_pos": (heading.getX(), 0, row_top),
                        "party_align": TextNode.ALeft,
                        "party_color": self.ui.PAPER,
                        "party_command": None,
                        "party_args": [],
                    },
                )
            )
            self._party_instances.append(instance_name)
        self.party_content.fit_content()

    def _build_paper_template(self, template_name, instance_name, values):
        widgets = self.layout_loader.instantiate_template(
            template_name, instance_name, values=values,
        )
        return next(iter(widgets.values()))

    def _choose_paper_member(self, index):
        members = self.paper_party_members()
        if not members:
            return
        self.selected_member_index = max(0, min(int(index), len(members) - 1))
        self._refresh_party_panel()
        self.on_paper_party_selected(self.selected_member_index)

    def _select_paper_member(self, offset):
        members = self.paper_party_members()
        if not members:
            return
        self._choose_paper_member(self.selected_member_index + offset)

    def on_paper_party_selected(self, index):
        """Handle a party-panel selection on pages that allow it."""

    def _debug_buffer_text(self):
        if not getattr(self.ui, "test_mode", False):
            return ""
        return "\n".join(getattr(self.ui, "debug_messages", ()))

    def _append_debug_message(self, _message):
        self._refresh_debug_panel()

    def _refresh_debug_panel(self):
        if self.debug_frame is None:
            return
        text = self._debug_buffer_text()
        if self.debug_label is not None:
            self.debug_label.destroy()
            if self._debug_instance:
                self.layout_loader.forget_instance(self._debug_instance)
            self.debug_label = None
        canvas_left, canvas_right, line_count = self._debug_canvas_metrics(text)
        self.debug_frame["canvasSize"] = (
            canvas_left,
            canvas_right,
            -line_count * self.CANVAS_LINE,
            self.CANVAS_TOP,
        )
        self._debug_revision += 1
        self._debug_instance = f"debug_{self._debug_revision}"
        self.debug_label = self._build_paper_template(
            "debug_text",
            self._debug_instance,
            {
                "debug_canvas": self.debug_frame.getCanvas(),
                "debug_text": str(text or ""),
                "debug_width": self.debug_width,
                "debug_pos": (canvas_left + 0.02, 0, self.CANVAS_TEXT_Z),
            },
        )
        self.debug_frame.verticalScroll["value"] = 1 if text and line_count > 6 else 0

    def _debug_canvas_metrics(self, text):
        pad = min(0.06, (self.debug_bounds[1] - self.debug_bounds[0]) * 0.08)
        canvas_left = self.debug_bounds[0] + pad
        canvas_right = self.debug_bounds[1] - pad
        lines = str(text or "").splitlines() or [""]
        wrapped_lines = sum(
            max(1, len(textwrap.wrap(line, width=self.debug_width))) for line in lines
        )
        line_count = max(6, wrapped_lines + 1)
        return canvas_left, canvas_right, line_count

    def destroy_paper_chrome(self):
        """Release the debug listener and fitted party panel."""
        if hasattr(self.ui, "remove_debug_listener"):
            self.ui.remove_debug_listener(self._append_debug_message)
        if getattr(self, "party_content", None) is not None:
            self.party_content.destroy()
            self.party_content = None
        if self.debug_label is not None:
            self.debug_label.destroy()
            self.debug_label = None
