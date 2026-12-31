"""The in-game, matte-style scene screen.

Scenes are deliberately data-driven.  A scene is an iterable of page mappings
with ``art`` and ``text`` keys, followed by optional ``choices`` on the scene
or on its final page.  This keeps the screen useful before the world/story
systems exist and gives those systems a small, stable UI boundary later.
"""

from pathlib import Path
import textwrap

from direct.showbase.DirectObject import DirectObject
from direct.showbase.MessengerGlobal import messenger
from panda3d.core import CardMaker, Filename, TextNode

from protocol.views import SceneView
from ui.pages.character_sheet_page import CharacterSheet
from ui.layout import LayoutLoader, ui_layout_values


def _scene_mapping(scene):
    """Convert a server scene into the mapping form this page renders."""
    if not isinstance(scene, SceneView):
        return scene
    return {
        "pages": [{"art": page.art, "text": page.text} for page in scene.pages],
        "choices": [
            {"label": choice.label, "value": choice.value} for choice in scene.choices
        ],
        "show_choices_immediately": scene.show_choices_immediately,
    }


class MatteMenu(DirectObject):
    """Display a sequence of art-and-text pages and then scene choices."""

    def __init__(
        self, base, ui, client, scene=None, art=None, text=None, choices=None
    ):
        super().__init__()
        self.base_window, self.ui, self.client = base, ui, client
        scene = _scene_mapping(scene)
        if scene is None and any(value is not None for value in (art, text, choices)):
            scene = {"art": art, "text": text or "", "choices": choices or []}
        self.scene = scene or self.default_scene()
        self.pages = self._pages_from_scene(self.scene)
        self.page_index = 0
        self._finished_pages = False
        self._modal_active = False
        self._art_card = None
        self.selected_member_index = 0
        self._character_sheet = None
        # The matte reference was 4:3, while conf.prc is now 1280x720.
        # Derive the horizontal geometry from the actual aspect ratio so the
        # scene uses the extra 16:9 width without changing its vertical rhythm.
        half_width = min(1.68, ui.screen_bounds[1] - 0.08)
        self.page_left, self.page_right = -half_width, half_width
        self.divider = -0.12
        self.story_width = self.page_right - self.page_left
        self.text_width = max(43, int(self.story_width * 19.5))
        layout_values = ui_layout_values(ui)
        party_bounds = (self.divider + 0.04, self.page_right, 0.20, 0.76)
        status_bounds = (self.divider + 0.04, self.page_right, -0.22, 0.16)
        layout_values.update(
            {
                "base_window": base,
                "art_bounds": (self.page_left, self.divider, -0.22, 0.76),
                "party_bounds": party_bounds,
                "status_bounds": status_bounds,
                "party_heading_pos": (
                    party_bounds[0] + 0.04,
                    0,
                    party_bounds[3] - 0.08,
                ),
                "party_hp_heading_pos": (
                    party_bounds[1] - 0.04,
                    0,
                    party_bounds[3] - 0.08,
                ),
                "status_text_pos": (
                    status_bounds[0] + 0.05,
                    0,
                    status_bounds[3] - 0.07,
                ),
                "story_bounds": (self.page_left, self.page_right, -0.78, -0.27),
                "story_canvas_size": (
                    self.page_left + 0.10,
                    self.page_right - 0.10,
                    -0.50,
                    0.42,
                ),
                "prompt_pos": (self.page_right - 0.05, 0, -0.81),
            }
        )
        self.layout_loader = LayoutLoader(self, ui, values=layout_values)
        self.widgets = self.layout_loader.load("matte_menu.xml")
        self.art_frame = self.widgets["art_frame"]
        self.party_frame = self.widgets["party_frame"]
        self.party_content = self.widgets["party_content"]
        self.status_frame = self.widgets["status_frame"]
        self.status_content = self.widgets["status_content"]
        self.status_label = self.widgets["status_label"]
        self.story_frame = self.widgets["story_frame"]
        self.prompt = self.widgets["prompt"]
        self.buttons = self.widgets["buttons"]
        self.story_label = None
        self._story_instance = None
        self._story_revision = 0
        self._party_instances = []
        self._party_revision = 0
        self._button_instances = []
        self._button_revision = 0
        self._make_party_panel()
        self._make_status_panel()
        self._bind_inputs()

    def _build_template(self, template_name, instance_name, values):
        widgets = self.layout_loader.instantiate_template(
            template_name,
            instance_name,
            values=values,
        )
        return next(iter(widgets.values()))

    def _bind_inputs(self):
        self.accept("enter", self.advance)
        self.accept("space", self.advance)
        self.accept("escape", self.handle_back)
        self.accept("arrow_up", self._select_member, [-1])
        self.accept("arrow_down", self._select_member, [1])

    @staticmethod
    def default_scene():
        return {
            "pages": [
                {
                    "art": "assets/scenes/slide1.png",
                    "text": "The road opens before you.  What waits beyond the next hill is not yet known.",
                }
            ],
            "choices": [],
        }

    @staticmethod
    def _pages_from_scene(scene):
        if isinstance(scene, dict):
            pages = scene.get("pages")
            if pages is None:
                pages = [{"art": scene.get("art"), "text": scene.get("text", "")}]
        else:
            pages = scene
        if isinstance(pages, str):
            pages = [{"text": pages}]
        return list(pages or [{"text": ""}])

    def _make_party_panel(self):
        self.party_labels = []
        self.party_hp_labels = []
        self._refresh_party_panel()

    def _refresh_party_panel(self):
        for label in self.party_labels + self.party_hp_labels:
            self.party_content.unregister_content_widget(label)
            label.destroy()
        for instance_name in self._party_instances:
            self.layout_loader.forget_instance(instance_name)
        self._party_instances.clear()
        self.party_labels.clear()
        self.party_hp_labels.clear()
        self._party_revision += 1
        members = self.client.state.party
        self.selected_member_index = min(
            self.selected_member_index, max(0, len(members) - 1)
        )
        heading = self.widgets["party_heading"]
        hp_heading = self.widgets["hp_heading"]
        row_top = heading.getZ() - 0.10
        for index, member in enumerate(members):
            ac = "-" if member.armor_class is None else member.armor_class
            selected = index == self.selected_member_index
            name_instance = f"party_{self._party_revision}_{index}_name"
            label = self._build_template(
                "party_text",
                name_instance,
                {
                    "party_text": f"{member.name or 'Unnamed':<18.18} {ac:>3}",
                    "party_pos": (heading.getX(), 0, row_top - index * 0.06),
                    "party_align": TextNode.ALeft,
                    "party_color": (1, 1, 1, 1) if selected else self.ui.PAPER,
                },
            )
            self._party_instances.append(name_instance)
            if selected:
                label["text_shadow"] = (1, 1, 1, 1)
                label.component("text0").textNode.setShadow(0.04, 0)
            self.party_labels.append(label)
            hp_color = (1, 1, 1, 1) if selected else self.ui.PAPER
            wounded = member.max_hp > 0 and member.current_hp * 2 <= member.max_hp
            if wounded:
                hp_color = (
                    (1, 0, 0, 1)
                    if member.current_hp * 4 <= member.max_hp
                    else (1, 1, 0, 1)
                )
            hp_instance = f"party_{self._party_revision}_{index}_hp"
            hp_label = self._build_template(
                "party_text",
                hp_instance,
                {
                    "party_text": str(member.current_hp),
                    "party_pos": (hp_heading.getX(), 0, row_top - index * 0.06),
                    "party_align": TextNode.ARight,
                    "party_color": hp_color,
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
                self._build_template(
                    "party_text",
                    instance_name,
                    {
                        "party_text": "(no party)",
                        "party_pos": (heading.getX(), 0, row_top),
                        "party_align": TextNode.ALeft,
                        "party_color": self.ui.PAPER,
                    },
                )
            )
            self._party_instances.append(instance_name)
        self.party_content.fit_content()

    def _select_member(self, offset):
        members = self.client.state.party
        if members:
            self.selected_member_index = max(
                0,
                min(
                    self.selected_member_index + offset,
                    len(members) - 1,
                ),
            )
            self._refresh_party_panel()

    def _view_member(self):
        members = self.client.state.party
        if not members:
            return
        self._refresh_party_panel()
        self.ignoreAll()
        for widget in self._scene_widgets():
            widget.hide()
        self.accept("adventure_sheet_back", self._close_character_sheet)
        self._character_sheet = CharacterSheet(
            self.base_window,
            self.ui,
            self.client,
            members[self.selected_member_index].id,
            back_event="adventure_sheet_back",
            allow_items=False,
            group="party",
        )
        self._character_sheet.display_character_sheet()

    def _scene_widgets(self):
        return (
            self.art_frame,
            self.party_frame,
            self.status_frame,
            self.story_frame,
            self.prompt,
            self.buttons,
        )

    def _close_character_sheet(self):
        self.ignore("adventure_sheet_back")
        self._character_sheet.ignoreAll()
        self._character_sheet.page_frame.destroy()
        self._character_sheet.button_frame.destroy()
        self._character_sheet = None
        for widget in self._scene_widgets():
            widget.show()
        self._bind_inputs()

    def _make_status_panel(self):
        self.status_label["text"] = self._status_text()
        self.status_content.fit_content()

    def _status_text(self):
        state = self.client.state
        area = state.area_id.replace("_", " ").upper()
        x, y = state.position
        return (
            f"AREA  {area}\nPOS   {x},{y}\nFACE  {state.facing.upper()}"
            f"\nTIME  {state.time_display}"
        )

    def _set_art(self, art):
        if self._art_card:
            self._art_card.removeNode()
            self._art_card = None
        if not art:
            return
        if hasattr(art, "getXSize"):
            texture = art
        else:
            path = Path(art)
            if not path.is_absolute():
                path = Path(__file__).resolve().parents[3] / path
            texture = self.base_window.loader.loadTexture(
                str(Filename.fromOsSpecific(str(path)))
            )
        if texture is None:
            return
        card = CardMaker("scene-art")
        card.setFrame(self.page_left + 0.12, self.divider - 0.10, -0.12, 0.64)
        self._art_card = self.art_frame.attachNewNode(card.generate())
        self._art_card.setTexture(texture)

    def _set_story(self, text):
        if self.story_label:
            self.story_label.destroy()
            self.layout_loader.forget_instance(self._story_instance)
        lines = str(text or "").splitlines() or [""]
        # DirectLabel wraps at render time, so include wrapped lines when
        # sizing the canvas; otherwise long prose would be clipped without a
        # useful scrollbar.
        wrapped_lines = sum(
            max(1, len(textwrap.wrap(line, width=self.text_width))) for line in lines
        )
        line_count = max(8, wrapped_lines + 1)
        canvas_left = self.page_left + 0.10
        canvas_right = self.page_right - 0.10
        self.story_frame["canvasSize"] = (
            canvas_left,
            canvas_right,
            -line_count * 0.065,
            0.42,
        )
        self._story_revision += 1
        self._story_instance = f"story_{self._story_revision}"
        self.story_label = self._build_template(
            "story_text",
            self._story_instance,
            {
                "story_canvas": self.story_frame.getCanvas(),
                "story_text": str(text or ""),
                "story_width": self.text_width,
                "story_pos": (canvas_left + 0.02, 0, 0.35),
            },
        )
        self.story_frame.verticalScroll["value"] = 0

    def display(self):
        self._refresh_party_panel()
        self._show_page()

    def show_scene(self, scene):
        scene = self.scene = _scene_mapping(scene)
        self.pages = self._pages_from_scene(scene)
        self.page_index = 0
        self._finished_pages = False
        self._refresh_party_panel()
        self.status_label["text"] = self._status_text()
        self._show_page()

    def _show_page(self):
        page = self.pages[self.page_index]
        self._set_art(page.get("art") if isinstance(page, dict) else None)
        self._set_story(page.get("text", "") if isinstance(page, dict) else page)
        self.prompt["text"] = "[ENTER / SPACE] CONTINUE"
        self.buttons.clear_items()
        for instance_name in self._button_instances:
            self.layout_loader.forget_instance(instance_name)
        self._button_instances.clear()
        self._add_button("View", self._view_member)
        if (
            isinstance(self.scene, dict)
            and self.scene.get("show_choices_immediately")
            and self.page_index == len(self.pages) - 1
        ):
            self._finished_pages = True
            self._show_choices()

    def advance(self):
        if self._modal_active or self._finished_pages:
            return
        if self.page_index < len(self.pages) - 1:
            self.page_index += 1
            self._show_page()
            return
        self._finished_pages = True
        self._show_choices()

    def _show_choices(self):
        choices = self.scene.get("choices", []) if isinstance(self.scene, dict) else []
        if not choices and isinstance(self.pages[-1], dict):
            choices = self.pages[-1].get("choices", [])
        self.prompt["text"] = ""
        if not choices:
            self._add_button("Back", self.handle_back)
            return
        for choice in choices:
            if isinstance(choice, str):
                label, value = choice, choice
            else:
                label, value = (
                    choice.get("label", "Choose"),
                    choice.get("value", choice),
                )
            self._add_button(label, self.handle_choice, value)

    def _add_button(self, label, command, value=None):
        self._button_revision += 1
        instance_name = f"scene_button_{self._button_revision}"
        self._build_template(
            "action_button",
            instance_name,
            {
                "button_text": label,
                "button_command": command,
                "button_args": [] if value is None else [value],
                "action_bar_parent": self.buttons,
            },
        )
        self._button_instances.append(instance_name)

    def handle_choice(self, choice):
        messenger.send("matte_menu_choice", [choice])

    def handle_back(self):
        if self._modal_active:
            return
        messenger.send("main_menu_requested")

    def destroy(self):
        """Release input bindings and page-owned scene art."""
        self.ignoreAll()
        if self._character_sheet is not None:
            self._character_sheet.ignoreAll()
        self.party_content.destroy()
        self.status_content.destroy()
        if self._art_card is not None:
            self._art_card.removeNode()
            self._art_card = None
