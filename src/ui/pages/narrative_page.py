from direct.showbase.DirectObject import DirectObject
from direct.showbase.MessengerGlobal import messenger
from direct.task import Task
from direct.task.TaskManagerGlobal import taskMgr
from panda3d.core import CardMaker
from panda3d.core import NodePath
import math
import textwrap

from ui.gui import asset_path, content_bounds, screen_margin
from ui.layout import LayoutLoader, ui_layout_values


class Narrative(DirectObject):
    GOLDEN_MAJOR = (math.sqrt(5) - 1) / 2
    CANVAS_TOP = 0.42
    CANVAS_TEXT_Z = 0.35
    CANVAS_LINE = 0.065

    def __init__(self, base, ui):
        #placeholders and defaults
        super().__init__()
        self.picture_sequence = []
        self.narrative_text = {}
        self.picture_position = 0
        self.narrative_position = 0
        self.active_picture = -1
        self.active_narrative = -1
        self.card = NodePath()
        self.page_flag = False
        #setup
        self.base_window = base
        self.ui = ui
        layout = self.layout_for_aspect(ui.screen_bounds[1])
        self.art_bounds = layout["narrative_art_bounds"]
        self.text_bounds = layout["narrative_text_bounds"]
        self.text_width = layout["narrative_text_width"]
        values = ui_layout_values(ui)
        values.update(layout)
        self.layout_loader = LayoutLoader(self, ui, values=values)
        self.widgets = self.layout_loader.load("narrative.xml")
        self.art_frame = self.widgets["art_frame"]
        self.text_frame = self.widgets["text_frame"]
        self.label = ui.make_label(
            self.text_frame.getCanvas(),
            "",
            scale=ui.BODY,
            pos=(self.text_bounds[0] + 0.06, 0, self.CANVAS_TEXT_Z),
            wordwrap=self.text_width,
            color=ui.PAPER,
        )
        self.accept('enter', self.page_turn)
        self.accept('space', self.page_turn)

    @classmethod
    def layout_for_aspect(cls, aspect):
        """Stretch the narrative art and text into the shared content box."""
        left, right, bottom, top = content_bounds(aspect)
        margin = screen_margin(aspect)
        inner_height = max(0.4, top - bottom - margin)
        art_height = inner_height * cls.GOLDEN_MAJOR
        art_bottom = top - art_height
        text_top = art_bottom - margin
        art_bounds = (left, right, art_bottom, top)
        text_bounds = (left, right, bottom, text_top)
        pad = 0.06
        canvas = (left + pad, right - pad, -0.50, cls.CANVAS_TOP)
        text_width = max(18, int((canvas[1] - canvas[0]) * 19.5))
        return {
            "narrative_art_bounds": art_bounds,
            "narrative_text_bounds": text_bounds,
            "narrative_canvas_size": canvas,
            "narrative_text_width": text_width,
        }

    def page_turn(self):
        self.page_flag = True

    def display_dummy_narrative(self):
        self.picture_sequence = [asset_path(f'scenes/slide{index}.png') for index in range(1, 6)]
        self.narrative_text = {0: ['slide1 - page1', 'slide1 - page2'],
                               1: ['slide2 - page1', 'slide2 - page2', 'slide2 - page3'],
                               2: ['slide3 - page1'],
                               3: ['slide4 - page1'],
                               4: ['slide5 - page1', 'slide5 - page2', 'slide5 - page3', 'slide5 - page4', 'slide5 - page5']}
        cm = CardMaker("card")
        left, right, bottom, top = self.art_bounds
        cm.setFrame(left, right, bottom, top)
        self.card = self.art_frame.attachNewNode(cm.generate())
        # Load the initial texture
        # initial_tex = self.base_window.loader.loadTexture(self.picture_sequence[0])
        # if initial_tex:
        #    self.card.setTexture(initial_tex)
        #    print("Initial texture loaded successfully")
        # else:
        #    print("Failed to load initial texture")
        # the image test should have loaded by now, wtf
        taskMgr.add(self.display_narrative, "display_narrative")

    def _set_text(self, text):
        self.label["text"] = str(text or "")
        lines = str(text or "").splitlines() or [""]
        wrapped_lines = sum(
            max(1, len(textwrap.wrap(line, width=self.text_width))) for line in lines
        )
        line_count = max(4, wrapped_lines + 1)
        canvas_left = self.text_bounds[0] + 0.06
        canvas_right = self.text_bounds[1] - 0.06
        self.text_frame["canvasSize"] = (
            canvas_left,
            canvas_right,
            -line_count * self.CANVAS_LINE,
            self.CANVAS_TOP,
        )
        self.label.setPos(canvas_left + 0.02, 0, self.CANVAS_TEXT_Z)
        self.text_frame.verticalScroll["value"] = 0

    def display_narrative(self, task):
        if self.active_picture != self.picture_position:
            picture_tex = self.base_window.loader.loadTexture(self.picture_sequence[self.picture_position])
            self.card.setTexture(picture_tex)
            self.active_picture = self.picture_position
            self.active_narrative = -1
            self.narrative_position = 0
            self.ui.debug_log(
                f"turning to picture {self.picture_position}, page is {self.narrative_position}"
            )
        if self.active_narrative != self.narrative_position:
            self._set_text(self.narrative_text[self.picture_position][self.narrative_position])
            self.active_narrative = self.narrative_position
            self.ui.debug_log(
                f"picture is {self.picture_position}, turning to page {self.narrative_position}"
            )
        if not self.page_flag:
            return Task.cont
        else:
            self.page_flag = False
            if self.narrative_position < len(self.narrative_text[self.picture_position]) - 1:
                self.narrative_position += 1
                return Task.again
            if self.picture_position < len(self.picture_sequence) - 1:
                self.picture_position += 1
                return Task.again
            else:
                messenger.send("demo_finished")
                return Task.done
