"""Centered modal for data-driven drama-roll encounters."""

import math

from direct.gui.DirectGui import DirectFrame
from direct.gui.OnscreenImage import OnscreenImage
from panda3d.core import TextureStage, TransparencyAttrib

from tools.generate_drama_dice import generate_assets
from ui.gui import asset_path


DIE_IMAGES = {
    "coinflip": "textures/drama_dice/coinflip.png",
    "d4": "textures/drama_dice/d4.png",
    "d6": "textures/drama_dice/d6.png",
    "d8": "textures/drama_dice/d8.png",
    "d10": "textures/drama_dice/d10.png",
    "d12": "textures/drama_dice/d12.png",
    "d20": "textures/drama_dice/d20.png",
    "percentile": "textures/drama_dice/percentile.png",
}
FACE_LABELS = {
    "d4": tuple(str(value) for value in range(1, 5)),
    "d6": ("1", "6", "2", "5", "3", "4"),
    "d8": tuple(str(value) for value in range(1, 9)),
    "d10": tuple(str(value) for value in range(1, 11)),
    "d10_percentile_tens": tuple(f"{value:02}" for value in range(0, 100, 10)),
    "d12": tuple(str(value) for value in range(1, 13)),
    "d20": tuple(str(value) for value in range(1, 21)),
}
FACE_COLUMNS = 4


def face_uv_range(die, value):
    """Return the texture UV range for a die face's atlas tile."""
    label = f"{value:02}" if die == "d10_percentile_tens" else str(value)
    index = FACE_LABELS[die].index(label)
    rows = math.ceil(len(FACE_LABELS[die]) / FACE_COLUMNS)
    column, row = index % FACE_COLUMNS, index // FACE_COLUMNS
    return (
        column / FACE_COLUMNS,
        (column + 1) / FACE_COLUMNS,
        1 - (row + 1) / rows,
        1 - row / rows,
    )


def percentile_face_values(value):
    """Return the displayed tens and ones faces for a 1–100 result."""
    if not 1 <= value <= 100:
        raise ValueError("Percentile results must be between 1 and 100")
    tens = 0 if value == 100 else value // 10 * 10
    ones = value % 10 or 10
    return tens, ones


def coin_face_name(value):
    """Return the visible coin side for a coin-flip result."""
    if value not in (1, 2):
        raise ValueError("Coin results must be 1 (heads) or 2 (tails)")
    return "heads" if value == 1 else "tails"


class DramaRollDialog:
    """Show a die, target disclosure, and one-shot roll/result controls."""

    def __init__(self, base, ui, encounter, roll, on_continue, result=None):
        generate_assets(missing_only=True)
        self.ui = ui
        self.encounter = encounter
        self.roll_callback = roll
        self.continue_callback = on_continue
        self.result = result
        self._destroyed = False
        self.percentile_ones_image = None

        self.frame = DirectFrame(
            parent=ui.base_frame,
            frameColor=(0, 0, 0, 0.72),
            frameSize=ui.screen_bounds,
        )
        self.frame.setTransparency(TransparencyAttrib.MAlpha)
        self.panel = DirectFrame(
            parent=self.frame,
            frameColor=ui.PAPER,
            frameSize=(-0.92, 0.92, -0.62, 0.62),
        )
        self.panel.setTransparency(TransparencyAttrib.MAlpha)

        spec = encounter.drama_roll
        self.title = ui.make_label(
            self.panel,
            encounter.name,
            scale=0.075,
            pos=(-0.14, 0, 0.43),
            wordwrap=19,
        )
        self.description = ui.make_label(
            self.panel,
            encounter.text,
            scale=0.052,
            pos=(-0.14, 0, 0.31),
            wordwrap=23,
        )
        self.image = OnscreenImage(
            image=asset_path(DIE_IMAGES[spec.die]),
            pos=(-0.55, 0, 0.04),
            scale=(0.26, 1, 0.26),
            parent=self.panel,
        )
        self.image.setTransparency(TransparencyAttrib.MAlpha)
        self.target_label = ui.make_label(
            self.panel,
            self._target_text(spec),
            scale=0.055,
            pos=(-0.14, 0, 0.05),
        )
        self.roll_label = ui.make_label(
            self.panel,
            "Ready to roll.",
            scale=0.055,
            pos=(-0.14, 0, -0.09),
        )
        self.outcome_label = ui.make_label(
            self.panel,
            "",
            scale=0.075,
            pos=(0, 0, -0.27),
        )
        self.roll_button = ui.make_button(self.panel, "Roll", self.roll)
        self.roll_button.setPos(-0.27, 0, -0.47)
        self.continue_button = ui.make_button(
            self.panel,
            "Continue",
            self._continue,
        )
        self.continue_button.setPos(0.27, 0, -0.47)
        self.continue_button.hide()
        if result is not None:
            self.show_result(result)

    @staticmethod
    def _target_text(spec):
        if not spec.reveal_target:
            return "Target: Concealed"
        return f"Target: Roll {spec.comparison} {spec.target:g}"

    def roll(self):
        if self._destroyed or self.result is not None:
            return
        result = self.roll_callback()
        self.show_result(result)
        if result.die == "coinflip":
            self.ui.play_coin_ting()
        else:
            self.ui.play_dice_roll()

    def show_result(self, result):
        self.result = result
        if result.die == "coinflip":
            face = coin_face_name(result.value)
            self.image.setImage(asset_path(f"textures/drama_dice/coin_{face}.png"))
            self.image.setTransparency(TransparencyAttrib.MAlpha)
            self.roll_label["text"] = f"The coin landed {face}."
        elif result.die == "percentile":
            tens_value, ones_value = percentile_face_values(result.value)
            self.image.setPos(-0.70, 0, 0.04)
            self.image.setScale(0.13, 1, 0.13)
            self._show_die_face(self.image, "d10_percentile_tens", tens_value)
            if self.percentile_ones_image is None:
                self.percentile_ones_image = OnscreenImage(
                    image=asset_path("textures/drama_dice/d10_roll_faces.png"),
                    pos=(-0.42, 0, 0.04),
                    scale=(0.13, 1, 0.13),
                    parent=self.panel,
                )
                self.percentile_ones_image.setTransparency(TransparencyAttrib.MAlpha)
            self._show_die_face(self.percentile_ones_image, "d10", ones_value)
            self.roll_label["text"] = f"Percentile roll: {result.roll_text}."
        else:
            self._show_die_face(self.image, result.die, result.value)
            self.roll_label["text"] = f"You rolled {result.value}."
        self.outcome_label["text"] = "SUCCESS" if result.success else "FAILURE"
        self.outcome_label["text_fg"] = (
            (0.12, 0.42, 0.16, 1) if result.success else (0.65, 0.12, 0.08, 1)
        )
        self.roll_button.hide()
        self.continue_button.show()

    @staticmethod
    def _show_die_face(image, die, value):
        image.setImage(asset_path(f"textures/drama_dice/{die}_roll_faces.png"))
        u0, u1, v0, v1 = face_uv_range(die, value)
        stage = TextureStage.getDefault()
        image.setTexScale(stage, u1 - u0, v1 - v0)
        image.setTexOffset(stage, u0, v0)
        image.setTransparency(TransparencyAttrib.MAlpha)

    def _continue(self):
        if self._destroyed or self.result is None:
            return
        if self.continue_callback() is not False:
            self.destroy()

    def destroy(self):
        if self._destroyed:
            return
        self._destroyed = True
        self.image.destroy()
        if self.percentile_ones_image is not None:
            self.percentile_ones_image.destroy()
        self.frame.destroy()
