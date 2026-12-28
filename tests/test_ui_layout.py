"""Data-driven DirectGUI layout construction tests."""

import pytest
from direct.showbase.ShowBase import ShowBase
from panda3d.core import GeomVertexReader, PNMImage, loadPrcFileData

from ui.layout import LayoutError, LayoutLoader


@pytest.fixture
def base():
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    show_base = ShowBase()
    try:
        yield show_base
    finally:
        show_base.destroy()


def _texture_u_max(card):
    geom = card.find("**/+GeomNode").node().getGeom(0)
    texcoords = GeomVertexReader(geom.getVertexData(), "texcoord")
    values = []
    while not texcoords.isAtEnd():
        values.append(texcoords.getData2f().x)
    return max(values)


def test_layout_builds_nested_widgets_typed_options_callbacks_and_radio_groups(base):
    selected = ["first"]
    callback_calls = []
    xml = """
    <layout>
      <radio-group name="choices" />
      <widget type="DirectFrame" name="panel">
        <option name="parent" ref="base_frame" />
        <option name="frameSize" type="tuple" value="-1, 1, -0.5, 0.5" />
        <option name="frameColor" type="list" value="0.1, 0.2, 0.3, 1" />
        <widget type="DirectButton" name="nested_button">
          <option name="text" value="Click me" />
          <option name="scale" type="float" value="0.05" />
          <option name="relief" type="none" />
          <option name="command" callback="on_click" />
          <option name="extraArgs" ref="button_args" />
        </widget>
      </widget>
      <widget type="DirectRadioButton" name="first_choice" radio-group="choices">
        <option name="parent" ref="panel" />
        <option name="text" value="First" />
        <option name="variable" ref="selected" />
        <option name="value" type="list" value="first" />
      </widget>
      <widget type="DirectRadioButton" name="second_choice" radio-group="choices">
        <option name="parent" ref="panel" />
        <option name="text" value="Second" />
        <option name="variable" ref="selected" />
        <option name="value" type="list" value="second" />
      </widget>
    </layout>
    """
    loader = LayoutLoader(
        page=object(),
        ui=None,
        values={
            "base_frame": base.aspect2d,
            "button_args": ["from-layout"],
            "selected": selected,
        },
        handlers={"on_click": lambda *args: callback_calls.append(args)},
    )

    widgets = loader.load_xml(xml)

    assert widgets["nested_button"].getParent() == widgets["panel"]
    assert tuple(widgets["panel"]["frameSize"]) == (-1, 1, -0.5, 0.5)
    assert widgets["panel"]["frameColor"] == [0.1, 0.2, 0.3, 1]
    assert widgets["nested_button"]["scale"] == 0.05
    assert widgets["nested_button"]["relief"] is None
    assert widgets["first_choice"]["others"] is widgets["second_choice"]["others"]
    widgets["nested_button"]["command"](*widgets["nested_button"]["extraArgs"])
    assert callback_calls == [("from-layout",)]


def test_explicit_button_frames_drive_sizer_measurements_and_nested_positions(base):
    xml = """
    <layout>
      <widget type="DirectFrame" name="panel">
        <option name="parent" ref="base_frame" />
        <option name="pos" type="tuple" value="0.2, 0, 0.3" />
        <option name="frameSize" type="tuple" value="-1, 1, -1, 1" />
        <widget type="DirectGridSizer" name="grid">
          <option name="numRows" type="int" value="1" />
          <option name="numColumns" type="int" value="2" />
          <option name="itemMargin" type="tuple" value="0.01, 0.01, 0.01, 0.01" />
          <option name="pos" type="tuple" value="0.1, 0, 0.2" />
        </widget>
      </widget>
      <widget type="DirectButton" name="long_button">
        <option name="parent" ref="grid" />
        <option name="text" value="A wide label" />
        <option name="scale" type="float" value="0.05" />
        <option name="frameSize" type="tuple" value="-2, 2, -1, 1" />
      </widget>
      <widget type="DirectButton" name="short_button">
        <option name="parent" ref="grid" />
        <option name="text" value="I" />
        <option name="scale" type="float" value="0.05" />
        <option name="frameSize" type="tuple" value="-2, 2, -1, 1" />
      </widget>
      <add parent="grid" child="long_button" row="0" column="0" />
      <add parent="grid" child="short_button" row="0" column="1" />
    </layout>
    """
    loader = LayoutLoader(
        page=object(),
        ui=None,
        values={"base_frame": base.aspect2d},
    )

    widgets = loader.load_xml(xml)
    long_button = widgets["long_button"]
    short_button = widgets["short_button"]

    assert tuple(long_button.guiItem.getFrame()) == (-2, 2, -1, 1)
    assert long_button.getWidth() == pytest.approx(4)
    assert long_button.getHeight() == pytest.approx(2)
    assert short_button.getWidth() == pytest.approx(4)
    assert long_button.getParent() == widgets["grid"]
    assert tuple(long_button.getPos(base.aspect2d)) == pytest.approx((0.31, 0, 0.51))
    assert short_button.getX() - long_button.getX() == pytest.approx(0.22)


def test_xml_viewport_fills_nested_parent_and_resizes_with_its_geometry(base):
    xml = """
    <layout>
      <widget type="DirectFrame" name="panel">
        <option name="parent" ref="base_frame" />
        <option name="frameSize" type="tuple" value="-1, 1, -0.5, 0.5" />
        <option name="pos" type="tuple" value="0.2, 0, 0.3" />
        <option name="scale" type="tuple" value="1.5, 1, 0.5" />
        <widget type="Viewport3D" name="viewport">
          <option name="base" ref="base_window" />
          <option name="scene" ref="scene" />
          <option name="fillParent" type="bool" value="true" />
          <option name="pixelHeight" type="int" value="120" />
          <option name="lensType" value="perspective" />
          <option name="fieldOfView" type="float" value="75" />
        </widget>
      </widget>
    </layout>
    """
    loader = LayoutLoader(
        page=object(),
        ui=None,
        values={"base_frame": base.aspect2d, "base_window": base, "scene": base.render},
    )

    widgets = loader.load_xml(xml)
    panel = widgets["panel"]
    viewport = widgets["viewport"]

    assert viewport.getParent() == panel
    assert tuple(viewport.getPos(panel)) == pytest.approx((0, 0, 0))
    assert tuple(viewport["frameSize"]) == tuple(panel["frameSize"])
    assert viewport._buffer.getYSize() == 120
    assert viewport._buffer.getXSize() / viewport._buffer.getYSize() == pytest.approx(6)
    assert viewport._camera.node().getLens().getAspectRatio() == pytest.approx(6)
    assert _texture_u_max(viewport._art_card) == pytest.approx(
        viewport._buffer.getXSize() / viewport.texture.getXSize()
    )

    panel["frameSize"] = (-0.5, 0.5, -0.5, 0.5)
    viewport.sync_viewport()

    assert tuple(viewport["frameSize"]) == tuple(panel["frameSize"])
    assert viewport._buffer.getXSize() / viewport._buffer.getYSize() == pytest.approx(3)
    assert viewport._camera.node().getLens().getAspectRatio() == pytest.approx(3)
    assert _texture_u_max(viewport._art_card) == pytest.approx(
        viewport._buffer.getXSize() / viewport.texture.getXSize()
    )

    viewport.destroy()


def test_xml_viewport_preserves_fixed_bounds_orthographic_lens_and_idempotent_cleanup(base):
    xml = """
    <layout>
      <widget type="DirectFrame" name="panel">
        <option name="parent" ref="base_frame" />
        <option name="frameSize" type="tuple" value="-1, 1, -0.5, 0.5" />
        <option name="scale" type="tuple" value="1.5, 1, 0.5" />
        <widget type="Viewport3D" name="viewport">
          <option name="base" ref="base_window" />
          <option name="scene" ref="scene" />
          <option name="frameSize" type="tuple" value="-0.5, 0.5, -0.25, 0.25" />
          <option name="pos" type="tuple" value="0.25, 0, -0.1" />
          <option name="pixelHeight" type="int" value="96" />
          <option name="lensType" value="orthographic" />
          <option name="filmHeight" type="float" value="24" />
        </widget>
      </widget>
    </layout>
    """
    loader = LayoutLoader(
        page=object(),
        ui=None,
        values={"base_frame": base.aspect2d, "base_window": base, "scene": base.render},
    )
    widgets = loader.load_xml(xml)
    viewport = widgets["viewport"]

    assert tuple(viewport["frameSize"]) == (-0.5, 0.5, -0.25, 0.25)
    assert tuple(viewport.getPos(widgets["panel"])) == pytest.approx((0.25, 0, -0.1))
    assert viewport._buffer.getYSize() == 96
    assert viewport._buffer.getXSize() / viewport._buffer.getYSize() == pytest.approx(6)
    lens = viewport._camera.node().getLens()
    assert lens.getFilmSize()[1] == pytest.approx(24)
    assert lens.getFilmSize()[0] / lens.getFilmSize()[1] == pytest.approx(6)

    viewport.destroy()
    viewport.destroy()

    assert viewport._buffer is None
    assert viewport._camera is None
    assert viewport._art_card is None
    assert viewport.texture is None


def test_xml_viewport_renders_scene_to_its_texture(base):
    xml = """
    <layout>
      <widget type="DirectFrame" name="panel">
        <option name="parent" ref="base_frame" />
        <option name="frameSize" type="tuple" value="-1, 1, -1, 1" />
        <widget type="Viewport3D" name="viewport">
          <option name="base" ref="base_window" />
          <option name="scene" ref="scene" />
          <option name="fillParent" type="bool" value="true" />
          <option name="pixelHeight" type="int" value="48" />
          <option name="clearColor" type="tuple" value="0.2, 0.4, 0.8, 1" />
        </widget>
      </widget>
    </layout>
    """
    loader = LayoutLoader(
        page=object(),
        ui=None,
        values={"base_frame": base.aspect2d, "base_window": base, "scene": base.render},
    )
    viewport = loader.load_xml(xml)["viewport"]

    try:
        base.graphicsEngine.renderFrame()
        image = PNMImage()
        assert viewport._buffer.getScreenshot(image)
        assert image.getXSize() > 0
        center = image.getXel(image.getXSize() // 2, image.getYSize() // 2)
        assert center[2] > center[0]
    finally:
        viewport.destroy()


def test_template_instances_use_runtime_data_overrides_and_sizer_positions(base):
    xml = """
    <layout>
      <widget type="DirectGridSizer" name="items">
        <option name="parent" ref="base_frame" />
        <option name="numColumns" type="int" value="2" />
        <option name="numRows" type="int" value="2" />
        <option name="frameColor" type="tuple" value="0, 0, 0, 0" />
      </widget>
      <template name="item">
        <widget type="DirectCheckButton" name="check">
          <option name="parent" ref="items" />
          <option name="text" ref="label" />
          <option name="indicatorValue" ref="selected" />
          <option name="command" callback="on_select" />
          <option name="extraArgs" ref="args" />
        </widget>
        <add parent="items" child="check" row-ref="row" column-ref="column" />
      </template>
    </layout>
    """
    calls = []
    loader = LayoutLoader(
        page=object(),
        ui=None,
        values={"base_frame": base.aspect2d},
        handlers={"on_select": lambda *args: calls.append(args)},
    )
    loader.load_xml(xml)

    created = loader.instantiate_template(
        "item", "first", values={"label": "Ada", "selected": True,
                                   "args": ["Ada"], "row": 0, "column": 1},
        overrides={"check": {"text_fg": (1, 0, 0, 1)}},
    )

    check = created["first.check"]
    assert check["text"] == "Ada"
    assert check["indicatorValue"] is True
    assert tuple(check.component("text0").textNode.getTextColor()) == (1, 0, 0, 1)
    check["command"](True, *check["extraArgs"])
    assert calls == [(True, "Ada")]
    assert check.getParent() == loader.widgets["items"]


@pytest.mark.parametrize(
    "xml",
    [
        '<layout><widget type="MissingWidget" name="bad" /></layout>',
        '<layout><widget type="DirectLabel" name="bad"><option name="text_scale" type="bool" value="sometimes" /></widget></layout>',
        '<layout><widget type="DirectLabel" name="bad"><option name="text_font" ref="missing" /></widget></layout>',
        '<layout><widget type="DirectButton" name="bad"><option name="command" callback="missing" /></widget></layout>',
        '<layout><template name="missing-template" /></layout>',
    ],
)
def test_layout_rejects_unknown_widgets_and_bad_references(base, xml):
    loader = LayoutLoader(page=object(), ui=None, values={"base_frame": base.aspect2d})

    with pytest.raises(LayoutError):
        loader.load_xml(xml)


def test_layout_file_resolution_does_not_depend_on_current_directory(base, tmp_path, monkeypatch):
    layout_path = tmp_path / "sample.xml"
    layout_path.write_text(
        '<layout><widget type="DirectLabel" name="label">'
        '<option name="parent" ref="base_frame" />'
        '<option name="text" value="loaded" />'
        '</widget></layout>',
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path.parent)
    loader = LayoutLoader(page=object(), ui=None, values={"base_frame": base.aspect2d})

    assert loader.load_file(layout_path)["label"]["text"] == "loaded"