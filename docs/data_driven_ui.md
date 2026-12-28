# XML-driven UI layouts

The DirectGUI screens `cover`, `main_menu`, `party_assign`, `delete_character`,
both character-creation stages, `character_sheet`, `item_management`,
`matte_menu`, `narrative`, and `test_pages`, plus exploration and combat
viewports, use `src/ui/layouts/*.xml` to describe their widget trees and
placement. Page classes still own game state, dynamic data, event handlers, and
decisions; they pass those values into `LayoutLoader` explicitly. The XML files
are resolved relative to `src/ui/layout.py`, not the current working directory.

## Layout structure

Each file has a `<layout>` root. A `<widget>` declares a named control and its
constructor type. Options use the native DirectGUI option names and are passed
through to that constructor:

```xml
<layout>
  <widget type="DirectFrame" name="panel">
    <option name="parent" ref="base_frame" />
    <option name="frameSize" type="tuple" value="-1, 1, -0.5, 0.5" />
    <widget type="DirectLabel" name="title">
      <option name="text" value="Welcome" />
      <option name="text_font" ref="label_font" />
      <option name="text_scale" ref="TITLE_TEXT_SCALE" />
    </widget>
  </widget>
</layout>
```

Nested widgets inherit their enclosing widget as `parent` unless an explicit
`parent` option is provided. Top-level widgets normally reference
`base_frame`. A control's `name` is available in the loader's widget map and
can be used as an option reference by later widgets.

### Typed values and references

An option without a type is a string. Supported `type` values are `str`, `int`,
`float`, `bool`, `none`, `tuple`, and `list`. Boolean values must be `true` or
`false`; `none` has no value. Tuples and lists are comma-separated scalar
values, with scalar numbers, booleans, and `none` converted to their Python
types. For object values (fonts, colors, callback arguments, model objects,
dynamic text, and similar data), use `ref` rather than serializing Python into
the XML:

```xml
<option name="parent" ref="base_frame" />
<option name="text" ref="character_name" />
<option name="extraArgs" ref="callback_args" />
```

`ui_layout_values(ui)` registers the shared theme names such as `SAFE`,
`BUTTON`, `GOLD`, `label_font`, and `selection_font`. Each page can add local
runtime names, such as `character_rows` or a template's `character_name`.
References resolve only against those supplied values, named widgets, or
declared radio groups; XML does not evaluate Python expressions or import
objects.

### Callbacks, groups, and sizers

Bind a widget option to a named page callback with `callback`:

```xml
<option name="command" callback="handle_confirm" />
```

The page passes an explicit handler map to `LayoutLoader`. Keep dynamic
arguments in `extraArgs`, registered as normal values. A radio group is declared
once and attached to radio controls with the `radio-group` widget attribute;
the loader supplies the shared mutable list as DirectGUI's `others` option.

Use `<add>` to express container ordering and grid coordinates. Without
coordinates it calls `addItem(widget)`; a grid item uses both `row` and
`column`, or `row-ref` and `column-ref` for runtime positions:

```xml
<add parent="button_frame" child="confirm_button" row="0" column="1" />
```

Keep the row/column order used by the target sizer. The XML names DirectGUI
options unchanged, including their established capitalization and specialized
option sets.

### Coordinates, frames, and the tutorial reference

`docs/references/pandagui.pdf`, Chapter 6, recommends separating UI design from
program logic by describing controls in XML, keeping named controls available to
a Python handler, and binding actions to application methods. Its `GuiBuilder`
example is deliberately a starting point: its parameter parser and constructors
cover only a small subset of DirectGUI options and controls. This loader keeps
that separation while extending it with typed values, explicit references,
project-specific controls, nested parents, and reusable templates rather than
copying the tutorial's limited parser.

`frameSize` is the control's local left, right, bottom, and top bounds. `pos`
places the widget relative to its parent, and the widget's scale applies to its
local dimensions. A child nested in a frame therefore uses that frame's local
coordinate space; its position is not an absolute screen coordinate. For a
control with an explicit `frameSize`, the loader reapplies the option after
construction so text initialization cannot leave stale measured bounds for a
containing sizer.

Sizers reparent and position their children. `DirectGridSizer` measures each
child's frame bounds and scale, then adds `itemMargin` to determine cell sizes;
its `pad` positions the first cell. With `autoUpdateFrameSize` disabled,
`boxAlign` does not center the items inside the grid. For the main menu's two
equal columns, each button frame is 14 units wide at scale `0.045` (0.63 screen
units), and each side has a 0.01 margin, making each cell 0.65 units wide. A
horizontal pad of `-0.335` places the button centers symmetrically at about
`-0.325` and `0.325`. Prefer sizer row/column placement over child `pos` values
when a sizer owns layout, so frame sizing and nesting remain predictable.

### Reusable templates

A `<template>` contains named widgets and optional `<add>` entries, but is not
created when the containing layout loads. A page creates it when its dynamic
data is known:

```python
widgets = layout.instantiate_template(
    "character_checkbox",
    "character_0",
    values={"character_name": character.name, "callback_args": [character]},
    overrides={"check_button": {"indicatorValue": selected}},
)
```

Created widget names are prefixed with the instance name (for example,
`character_0.check_button`). Runtime option overrides are useful when a
control's value is derived by Python rather than stored in the XML. The current
party, deletion, item-management, character-creation, and matte-scene screens
use templates for data-driven controls while preserving their existing Python
selection rules. When a refresh disposes a template's controls, call
`forget_instance(instance_name)` after the owning page has removed those nodes;
this drops the loader's references so the same layout can safely create new
instances during later refreshes.

## Supported widget constructors

The loader uses an explicit constructor registry. It currently includes the
DirectGUI controls used in the project (`DirectButton`, `DirectCheckButton`,
`DirectEntry`, `DirectFrame`, `DirectLabel`, `DirectOptionMenu`,
`DirectRadioButton`, and `DirectScrolledFrame`), `OnscreenImage`, the project
controls (`ActionBar`, `FittedContentFrame`, `HandCheckButton`,
`HandRadioButton`), and the used `DirectBoxSizer`, `DirectGridSizer`, and
`Viewport3D`. Add a new constructor to the registry in `src/ui/layout.py`
deliberately before referencing it from a layout.

### Nested 3D viewports

`Viewport3D` is a `DirectFrame`-compatible widget registered by
`src/ui/layout.py`. It owns its texture buffer, camera, texture card, geometry
sync task, and teardown. Put it under a frame with the normal nested `parent`
reference; `fillParent="true"` copies the parent's `frameSize` and follows later
bound changes. Otherwise, set `frameSize` and `pos` directly, just as for other
widgets. Frame geometry and transforms determine the buffer aspect ratio, while
`pixelHeight` controls its render resolution.

The viewport supports `lensType="perspective"` with `fieldOfView`, or
`lensType="orthographic"` with `filmHeight`; `near`, `far`, `clearColor`, and
`textureName` are also explicit XML options. Exploration and combat declare
their viewport placement and lens settings in `exploration.xml` and
`combat.xml`. Their Python pages still own the 3D world, camera movement, and
gameplay; page teardown calls `Viewport3D.destroy()` to release the output and
camera.

### Fitted text content

`FittedContentFrame` is a transparent nested frame for labels that must stay
within a responsive panel. The layout loader registers its child widgets, and
the frame measures their local bounds and uniformly scales and positions the
whole group inside the parent's current `frameSize`, with the configured
`fitMargin`. The labels retain their normal DirectGUI text components, and
their original size is never enlarged. It rechecks while the page is active, so
changed text, rebuilt party rows, and resized panels are handled. Call
`destroy()` with the page to stop its geometry task. The shared matte layout
uses fitted containers for the party list and area/status indicator; matte,
exploration, and combat therefore share the same containment behavior.

Unknown widgets, malformed typed options, unresolved references, and unbound
callbacks raise `LayoutError` during layout construction.

## Migrating another page

1. Add a layout file under `src/ui/layouts/` for the fixed widget tree and
   sizer placement.
2. Keep state transitions and game rules in the page class; register only the
   runtime values and callback methods needed by its layout.
3. Use a template for controls repeated from runtime data instead of creating
   each repeated control directly in Python.
4. Add offscreen tests for the widget options, callback arguments, and relevant
   navigation flow.

All current DirectGUI page trees and the exploration/combat viewport widgets
are described by XML. Runtime calculations, dynamic data, event handlers,
generated decorative underlines, and the exploration/combat 3D world scenes
remain in Python. The slideshow's timed `CardMaker` artwork also remains
code-owned because it is a timed 3D scene rather than a GUI page tree.