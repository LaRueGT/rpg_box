"""Shared DirectGUI design system using explicit Aspect2D coordinates."""

from pathlib import Path
from itertools import count

from direct.gui.DirectGui import DirectButton, DirectFrame, DirectLabel
from direct.gui.DirectCheckButton import DirectCheckButton
from direct.gui.DirectRadioButton import DirectRadioButton
from direct.gui import DirectGuiGlobals as DGG
from direct.task import Task
from panda3d.core import (
    Filename,
    NodePath,
    Point3,
    TextNode,
    TextureStage,
    TransparencyAttrib,
)

from tools.sounds.generate_sounds import generate_sounds
from ui.audio import GameAudio
from ui import variants


_ACTION_BAR_TASK_IDS = count()

SCREEN_MARGIN_FRACTION = 0.01
ACTION_BUTTON_FRAME = (-0.23, 0.23, -0.07, 0.07)
ACTION_BUTTON_CELL_START = 0.27


def screen_margin(aspect):
    """Return the shared on-screen margin, using 1% of screen width."""
    return 2.0 * float(aspect) * SCREEN_MARGIN_FRACTION


def action_button_top(aspect, button_frame_size=ACTION_BUTTON_FRAME):
    """World Z of the top edge of the bottom action buttons."""
    half_height = (button_frame_size[3] - button_frame_size[2]) / 2
    return -1.0 + screen_margin(aspect) + 2 * half_height


def content_bounds(aspect):
    """Return the shared page panel bounds above the reserved action-bar band."""
    aspect = float(aspect)
    margin = screen_margin(aspect)
    return (
        -aspect + margin,
        aspect - margin,
        action_button_top(aspect) + margin,
        1.0 - margin,
    )


DEBUG_SNAP_PAD = 0.03


def _debug_text_canvas_extent(label):
    """Return the debug label's text bottom and top in canvas coordinates."""
    try:
        text = label.component("text0")
    except Exception:
        text = None
    label_z = float(label.getZ())
    if text is None:
        return label_z - 0.04, label_z
    scale_value = text.getScale()
    if isinstance(scale_value, (tuple, list)):
        scale = float(scale_value[1] if len(scale_value) > 1 else scale_value[0])
    else:
        scale = float(getattr(scale_value, "z", scale_value))
    scale = scale or 0.04
    node = text.textNode
    bottom = label_z + float(node.getBottom()) * scale
    top = label_z + float(node.getTop()) * scale
    if top < bottom:
        return top, bottom
    return bottom, top


def snap_debug_panel(frame, label, pad=DEBUG_SNAP_PAD):
    """Snap a debug panel so the newest line sits on the bottom edge."""
    if frame is None or label is None:
        return
    if getattr(frame, "isEmpty", lambda: False)():
        return
    canvas_left, canvas_right, _canvas_bottom, canvas_top = frame["canvasSize"]
    text_bottom, text_top = _debug_text_canvas_extent(label)
    frame_bottom = frame["frameSize"][2]
    frame_top = frame["frameSize"][3]
    visible_height = max(pad * 2.0, frame_top - frame_bottom)
    content_top = max(float(canvas_top), text_top + pad)
    if content_top - (text_bottom - pad) <= visible_height:
        canvas_bottom = content_top - visible_height
        label.setZ(label.getZ() + (canvas_bottom + pad) - text_bottom)
    else:
        canvas_bottom = text_bottom - pad
    frame["canvasSize"] = (canvas_left, canvas_right, canvas_bottom, content_top)
    overflows = (content_top - canvas_bottom) > visible_height + 1e-6
    frame.verticalScroll["value"] = 1 if overflows else 0


def action_bar_pos(
    aspect,
    button_frame_size=ACTION_BUTTON_FRAME,
    button_cell_start=ACTION_BUTTON_CELL_START,
):
    """Place the action bar so the first button keeps 1% corner margins."""
    aspect = float(aspect)
    margin = screen_margin(aspect)
    half_width = (button_frame_size[1] - button_frame_size[0]) / 2
    half_height = (button_frame_size[3] - button_frame_size[2]) / 2
    return (
        -aspect + margin - button_cell_start + half_width,
        0,
        -1.0 + margin + half_height,
    )


def asset_path(name):
    return str(
        Filename.fromOsSpecific(
            str(Path(__file__).resolve().parents[2] / "assets" / name)
        )
    )


def drawing_options(kind):
    index = variants.variant_number(5)
    return dict(
        boxImage=(
            asset_path(f"ui/hand_{kind}_empty_{index}.png"),
            asset_path(f"ui/hand_{kind}_checked_{index}.png"),
            asset_path(f"ui/hand_{kind}_checked_{index}.png"),
        ),
        boxImageScale=0.5,
        boxRelief=None,
    )


class HandCheckButton(DirectCheckButton):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.indicator.setTransparency(TransparencyAttrib.MAlpha)
        self.initialiseoptions(HandCheckButton)

    def commandFunc(self, event):
        super().commandFunc(event)
        self.setIndicatorValue()


class HandRadioButton(DirectRadioButton):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.indicator.setTransparency(TransparencyAttrib.MAlpha)
        self.indicator["text"] = (" ", " ")
        self.initialiseoptions(HandRadioButton)

    def uncheck(self):
        super().uncheck()
        self.setIndicatorValue()


class ActionBar(DirectFrame):
    """Shared, aspect-aware bottom-left bar with fixed button cells."""

    def __init__(self, *args, **kwargs):
        self._items = []
        self.base_window = kwargs.pop("base_window", None)
        self.button_frame_size = kwargs.pop(
            "buttonFrameSize", ACTION_BUTTON_FRAME,
        )
        self.button_cell_start = float(
            kwargs.pop("buttonCellStart", ACTION_BUTTON_CELL_START)
        )
        self.button_cell_step = float(kwargs.pop("buttonCellStep", 0.49))
        super().__init__(*args, **kwargs)
        self._layout_task_name = None
        if self.base_window is not None:
            self._layout_task_name = f"action-bar-layout-{next(_ACTION_BAR_TASK_IDS)}"
            self.update_aspect()
            self.base_window.taskMgr.add(self._layout_task, self._layout_task_name)

    def update_aspect(self, aspect=None):
        """Keep the shared button cells anchored to the visible screen edge."""
        if aspect is None:
            if self.base_window is not None and getattr(self.base_window, "win", None) is not None:
                aspect = self.base_window.getAspectRatio()
            else:
                aspect = 1.33
        self.setPos(
            *action_bar_pos(aspect, self.button_frame_size, self.button_cell_start)
        )

    def _layout_task(self, task):
        if self.isEmpty() or getattr(self.base_window, "win", None) is None:
            return Task.done
        self.update_aspect()
        return Task.cont

    def addItem(self, element, **kwargs):
        # DirectGUI callers historically supplied either ``scale=.05`` or a
        # text_scale. Normalize both forms without letting a sizer resize the
        # frame or move the bar away from the lower-left anchor.
        current_scale = element.getScale().getX()
        if current_scale < 0.5:
            element["text_scale"] = (current_scale, current_scale)
        element.setScale(1)
        element["frameSize"] = self.button_frame_size
        element.reparentTo(self)
        element.setPos(
            self.button_cell_start + len(self._items) * self.button_cell_step,
            0,
            0,
        )
        self._items.append(element)

    def clear_items(self):
        for element in self._items:
            element.removeNode()
        self._items.clear()

    def destroy(self):
        if self._layout_task_name is not None:
            self.base_window.taskMgr.remove(self._layout_task_name)
            self._layout_task_name = None
        super().destroy()

_CONTENT_FIT_TASK_IDS = count()


class FittedContentFrame(DirectFrame):
    """Keep registered text widgets within this frame's parent bounds."""

    def __init__(self, *args, **kwargs):
        self._layout_parent = kwargs.get("parent")
        self.base = kwargs.pop("base", None)
        self.fit_margin = float(kwargs.pop("fitMargin", 0.025))
        self.fill_parent = kwargs.pop("fillParent", True)
        if self.base is None:
            raise ValueError("FittedContentFrame requires an explicit base object")
        if self.fit_margin < 0:
            raise ValueError("FittedContentFrame fitMargin cannot be negative")
        self._content_widgets = []
        self._destroyed = False
        self._collapsed = False
        kwargs.setdefault("frameColor", (0, 0, 0, 0))
        super().__init__(*args, **kwargs)
        self.initialiseoptions(FittedContentFrame)
        self._fit_task_name = f"content-fit-{next(_CONTENT_FIT_TASK_IDS)}"
        self.base.taskMgr.add(self._fit_task, self._fit_task_name)

    def register_content_widget(self, widget):
        if not any(registered is widget for registered in self._content_widgets):
            self._content_widgets.append(widget)

    def unregister_content_widget(self, widget):
        self._content_widgets = [
            entry for entry in self._content_widgets if entry is not widget
        ]

    def fit_content(self):
        """Fit whole child widgets into the current parent frame."""
        if self._destroyed or self.isEmpty():
            return
        parent = self._layout_parent
        target_bounds = tuple(self["frameSize"])
        if self.fill_parent and parent is not None and not parent.isEmpty():
            try:
                parent_bounds = tuple(parent["frameSize"])
            except (KeyError, TypeError):
                parent_bounds = None
            if parent_bounds is not None:
                target_bounds = parent_bounds
                if tuple(self["frameSize"]) != parent_bounds:
                    self["frameSize"] = parent_bounds

        left, right, bottom, top = target_bounds
        if right <= left or top <= bottom:
            self.hide()
            self._collapsed = True
            return
        if self._collapsed:
            self.show()
            self._collapsed = False

        points = []
        self._content_widgets = [
            widget for widget in self._content_widgets if not widget.isEmpty()
        ]
        for widget in self._content_widgets:
            x_min, x_max, z_min, z_max = widget.getBounds()
            matrix = widget.getMat(self)
            points.extend(
                matrix.xformPoint(Point3(x, 0, z))
                for x in (x_min, x_max)
                for z in (z_min, z_max)
            )
        if not points:
            return

        x_min = min(point.x for point in points)
        x_max = max(point.x for point in points)
        z_min = min(point.z for point in points)
        z_max = max(point.z for point in points)
        margin_x = min(self.fit_margin, (right - left) * 0.45)
        margin_z = min(self.fit_margin, (top - bottom) * 0.45)
        width = max(x_max - x_min, 1e-9)
        height = max(z_max - z_min, 1e-9)
        scale = min(
            1.0,
            (right - left - 2 * margin_x) / width,
            (top - bottom - 2 * margin_z) / height,
        )
        self.setScale(scale)
        self.setPos(left + margin_x - x_min * scale, 0, top - margin_z - z_max * scale)

    def _fit_task(self, task):
        if self._destroyed or self.isEmpty():
            return Task.done
        self.fit_content()
        return Task.cont

    def destroy(self):
        if self._destroyed:
            return
        self._destroyed = True
        self.base.taskMgr.remove(self._fit_task_name)
        self._content_widgets.clear()
        super().destroy()


class GuiRoot:
    """Common typography, colors, bounds, and reusable screen components."""

    LEFT, RIGHT = -1.33, 1.33
    BOTTOM, TOP = -1.0, 1.0
    SAFE = (-1.27, 1.27, -0.90, 0.90)
    TITLE, BODY, SMALL, BUTTON = 0.07, 0.05, 0.04, 0.045
    INK = (0.12, 0.07, 0.03, 1)
    GOLD = (0.82, 0.61, 0.22, 1)
    PAPER = (0.92, 0.84, 0.65, 0.96)
    PANEL = (0.10, 0.06, 0.03, 0.82)

    def __init__(self, base, test_mode=False):
        self.base_window = base
        self.test_mode = bool(test_mode)
        self.debug_messages = []
        self._debug_listeners = []
        root = Path(__file__).resolve().parents[2]
        sound_dir = root / "assets" / "sfx"
        generate_sounds(sound_dir, missing_only=True)
        self.reload_sounds()
        self.audio = GameAudio(base, base.loader)
        # aspect2d's horizontal extent is aspect-dependent.  A fixed +/-1.33
        # frame leaves gray bars on widescreen windows, so the root background
        # follows the actual display while child layouts retain safe padding.
        aspect = base.getAspectRatio()
        self.screen_bounds = (-aspect, aspect, self.BOTTOM, self.TOP)
        # Convert Windows paths to Panda3D's VFS format before loading.  Passing
        # the native ``C:\\...`` string directly makes the font loader fail.
        font_path = Filename.fromOsSpecific(
            str(root / "fonts" / "EBGaramond-VariableFont_wght.ttf")
        )
        wood_texture = Filename.fromOsSpecific(
            str(root / "assets" / "ui" / "wood_table_tex.jpg")
        )
        self.label_font = base.loader.loadFont(str(font_path))
        if self.label_font is None:
            raise RuntimeError(f"Unable to load UI font: {font_path}")
        selection_font_path = Filename.fromOsSpecific(
            str(root / "fonts" / "Caveat-VariableFont_wght.ttf")
        )
        self.selection_font = base.loader.loadFont(str(selection_font_path))
        if self.selection_font is None:
            raise RuntimeError(f"Unable to load selection font: {selection_font_path}")
        self.base_frame = DirectFrame(
            frameColor=(1, 1, 1, 1),
            frameSize=self.screen_bounds,
            pos=(0, 0, 0),
            frameTexture=str(wood_texture),
        )
        self.base_frame.guiItem.get_state_def(0).set_tex_scale(
            TextureStage.getDefault(), 1, 0.562
        )

    def reload_sounds(self):
        """Reload sound assets and update the default click sound."""
        sound_dir = Path(__file__).resolve().parents[2] / "assets" / "sfx"
        loader = self.base_window.loader
        footstep_paths = sorted(sound_dir.glob("footstep_*.wav"))
        click_paths = sorted(sound_dir.glob("button_click_*.wav"))
        dice_roll_paths = sorted(sound_dir.glob("dice_roll_*.wav"))
        coin_ting_paths = sorted(sound_dir.glob("coin_ting_*.wav"))
        if self.base_window.sfxManagerList:
            manager = self.base_window.sfxManagerList[0]
            for path in (
                footstep_paths + click_paths[:1] + dice_roll_paths + coin_ting_paths
            ):
                manager.uncacheSound(Filename.fromOsSpecific(str(path)))
        self.footstep_sounds = [
            loader.loadSfx(str(Filename.fromOsSpecific(str(path))))
            for path in footstep_paths
        ]
        self.dice_roll_sounds = [
            loader.loadSfx(str(Filename.fromOsSpecific(str(path))))
            for path in dice_roll_paths
        ]
        self.coin_ting_sounds = [
            loader.loadSfx(str(Filename.fromOsSpecific(str(path))))
            for path in coin_ting_paths
        ]
        click_sound = (
            loader.loadSfx(str(Filename.fromOsSpecific(str(click_paths[0]))))
            if click_paths
            else None
        )
        DGG.setDefaultClickSound(click_sound)
        audio = getattr(self, "audio", None)
        if audio is not None:
            audio.reload_wavs()

    def play_footstep(self):
        if self.footstep_sounds:
            variants.pick_variant(self.footstep_sounds).play()

    def play_dice_roll(self):
        if self.dice_roll_sounds:
            variants.pick_variant(self.dice_roll_sounds).play()

    def play_coin_ting(self):
        if self.coin_ting_sounds:
            variants.pick_variant(self.coin_ting_sounds).play()

    def play_cue(self, name):
        audio = getattr(self, "audio", None)
        if audio is not None:
            audio.play_cue(name)

    def play_encounter_music(self, subtype):
        audio = getattr(self, "audio", None)
        if audio is not None:
            audio.play_encounter(subtype)

    def play_combat_music(self):
        audio = getattr(self, "audio", None)
        if audio is not None:
            audio.play_combat_start()

    def play_camp_music(self):
        audio = getattr(self, "audio", None)
        if audio is not None:
            audio.play_camp()

    def stop_music(self):
        audio = getattr(self, "audio", None)
        if audio is not None:
            audio.stop_music()

    def make_label(
        self,
        parent,
        text="",
        scale=BODY,
        pos=(0, 0, 0),
        align=TextNode.ALeft,
        wordwrap=None,
        color=None,
    ):
        args = dict(
            parent=parent,
            text=text,
            text_font=self.label_font,
            text_scale=(scale, scale),
            text_align=align,
            pos=pos,
            frameColor=(0, 0, 0, 0),
            text_fg=color or self.INK,
        )
        if wordwrap is not None:
            args["text_wordwrap"] = wordwrap
        return DirectLabel(**args)

    def make_button(
        self, parent, text, command, extra_args=None, hotkey=False, scale=BUTTON
    ):
        """Make a uniform button; brackets visually isolate its keyboard hint."""
        shown = f"[{text[0]}] {text[1:]}" if hotkey and text else text
        return DirectButton(
            parent=parent,
            text=shown,
            text_font=self.label_font,
            text_scale=(scale, scale),
            text_fg=self.INK,
            frameColor=(0.78, 0.58, 0.25, 0.92),
            frameSize=(-0.23, 0.23, -0.07, 0.07),
            relief=DGG.FLAT,
            command=command,
            extraArgs=extra_args or [],
        )

    def debug_log(self, message):
        """Append one debug line and notify listeners while test mode is on."""
        text = "" if message is None else str(message)
        self.debug_messages.append(text)
        if not self.test_mode:
            return
        for callback in tuple(self._debug_listeners):
            callback(text)

    def add_debug_listener(self, callback):
        if callback not in self._debug_listeners:
            self._debug_listeners.append(callback)

    def remove_debug_listener(self, callback):
        self._debug_listeners = [
            listener for listener in self._debug_listeners if listener != callback
        ]

    def clear_gui(self):
        self.base_frame.node().removeAllChildren()

    def make_full_page_frame(self) -> NodePath:
        return DirectFrame(
            parent=self.base_frame,
            frameColor=self.PANEL,
            frameSize=content_bounds(self.screen_bounds[1]),
            pos=(0, 0, 0),
        )

    def make_grid_paper_page(self, page="character_sheet") -> NodePath:
        path = asset_path(f"ui/graph_sheet_{page}.png")
        frame = DirectFrame(
            parent=self.base_frame,
            frameColor=(1, 1, 1, 1),
            frameSize=self.SAFE,
            pos=(0, 0, 0),
            frameTexture=str(path),
        )
        return frame

    def make_button_row(self, parent=None, frame_color=(0, 0, 0, 0)) -> NodePath:
        # The first cell sits just inside the physical left edge; this also
        # keeps the bar correct when the window is wider than 4:3.
        return ActionBar(
            parent=parent if parent is not None else self.base_frame,
            base_window=self.base_window,
            frameColor=frame_color,
            frameSize=(0, 2.0, -0.09, 0.09),
            pos=action_bar_pos(self.screen_bounds[1]),
        )

    def make_content_frame(
        self, frame_color=PANEL, frame_size=(-1.18, 1.18, -0.62, 0.70), pos=(0, 0, 0)
    ) -> NodePath:
        return DirectFrame(
            parent=self.base_frame,
            frameColor=frame_color,
            frameSize=frame_size,
            pos=pos,
        )


Gui = GuiRoot
