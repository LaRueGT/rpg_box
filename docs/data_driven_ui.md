# XML-driven UI layouts

The DirectGUI screens `cover`, `main_menu`, `party_assign`, `delete_character`,
both character-creation stages, `character_sheet`, `item_management`,
`matte_menu`, `combat_page`, `narrative`, and `test_pages`, plus exploration and
combat viewports and the shared `paper_page` chrome, use
`src/ui/layouts/*.xml` to describe their widget trees and placement. Page classes still own dynamic data, event handlers, and page-level
decisions; they pass those values into `LayoutLoader` explicitly. The XML files
are resolved relative to `src/ui/layout.py`, not the current working directory.
Pages create a `LayoutLoader` with explicit values and handler bindings, then
call `load("layout.xml")`; `load_file(path)` and `load_xml(text)` are available
for controlled file loading and tests. The named `load()` form accepts a file
directly inside `src/ui/layouts/` (not a nested path). `append_layout()` adds
another layout into the same loader map without resetting widgets already
built; character creation, the character sheet, and item management use it to
attach `paper_page.xml`. The loader does not discover page attributes or bind
methods by name on its own.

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

Direct children of `<layout>` may be `<widget>`, `<radio-group>`, `<template>`,
`<defaults>`, or `<add>` elements. Radio-group names are declared before widgets are built;
templates are stored for explicit instantiation and are not built by `load()`.
The returned widget map (also available as `loader.widgets`) contains named
controls, including nested controls. Names are unique within one loaded layout.

Nested widgets inherit their enclosing widget as `parent` unless an explicit
`parent` option is provided. Top-level widgets normally reference
`base_frame`. A control's `name` is available in the loader's widget map and
can be used as an option reference by later widgets.

Typical page setup looks like this:

```python
values = ui_layout_values(ui)
values.update({"party_name": member.name})
loader = LayoutLoader(
    self,
    ui,
    values=values,
    handlers={"handle_confirm": self.handle_confirm},
)
widgets = loader.load("main_menu.xml")
```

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
`CONTENT_BOUNDS`, `BUTTON`, `GOLD`, `label_font`, and `selection_font`.
`CONTENT_BOUNDS` is the 1% content box computed from the current aspect ratio
(see below). Each page can add local runtime names, such as `character_rows`,
paper-page bounds, or a template's `character_name`.
Callers must pass the returned theme values (and any page-specific values) to
`LayoutLoader`; it does not add them implicitly. References resolve against
values supplied by the page, declared radio groups (`group.name`), and named
widgets already constructed in the current layout. A widget can refer to its
parent and earlier controls, but not a later, not-yet-built widget. XML does not
evaluate Python expressions or import objects. Tuple/list values are simple
comma-separated scalars, not a quoted or nested serialization format; use a
runtime `ref` for complex objects or strings that need commas.

### Callbacks, groups, and sizers

Bind a widget option to a named page callback with `callback`:

```xml
<option name="command" callback="handle_confirm" />
```

The page passes an explicit handler map to `LayoutLoader`. Keep dynamic
arguments in `extraArgs`, registered as normal values. A radio group is declared
once and attached to radio controls with the `radio-group` widget attribute;
the loader supplies the shared mutable list as DirectGUI's `others` option.
Callbacks are not looked up on the page automatically: each callback name must
be present and callable in the supplied handler map. A callback option cannot
also specify a `ref`, `type`, or literal `value`.

Use `<add>` to express container ordering and grid coordinates. Without
coordinates it calls `addItem(widget)`; a grid item uses both `row` and
`column`, or `row-ref` and `column-ref` for runtime positions:

```xml
<add parent="button_frame" child="confirm_button" row="0" column="1" />
```

Keep the row/column order used by the target sizer. The XML names DirectGUI
options unchanged, including their established capitalization and specialized
option sets. `<add>` must provide both integer coordinates or neither; it is a
layout-level element or a direct child of a template, not a child of a widget.

### Coordinates, frames, and the tutorial reference

The local-only `docs/references/pandagui.pdf` reading copy, Chapter 6,
recommends separating UI design from program logic by describing controls in
XML, keeping named controls available to a Python handler, and binding actions
to application methods. Open it from the local `docs/references/` folder; it is
not included in Git or repository clones. Its `GuiBuilder` example is
deliberately a starting point: its parameter parser and constructors cover
only a small subset of DirectGUI options and controls. This loader keeps that
separation while extending it with typed values, explicit references,
project-specific controls, nested parents, and reusable templates rather than
copying the tutorial's limited parser.

`frameSize` is the control's local left, right, bottom, and top bounds. `pos`
places the widget relative to its parent, and the widget's scale applies to its
local dimensions. A child nested in a frame therefore uses that frame's local
coordinate space; its position is not an absolute screen coordinate. For a
DirectFrame-derived control with an explicit non-`None` `frameSize`, the loader
reapplies the option after construction so text initialization cannot leave
stale measured bounds for a containing sizer.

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
control's value is derived by Python rather than stored in the XML; they are
applied after construction through that widget's `configure()` method, so use
references for constructor-time or non-configurable options. The method returns
the template's top-level controls, keyed by their prefixed names, while nested
controls are also available by their prefixed names in `loader.widgets`. The
current main-menu, party, deletion, character-sheet, item-management,
character-creation, test-pages, matte-scene, combat, and paper-page screens use
templates for data-driven controls. Pages render the choices the server
currently allows and keep only local presentation state. Template instance
names must be unique while registered. When a refresh disposes an instance, the
owning page must first destroy/remove its widgets, then call
`forget_instance(instance_name)`. That method only drops the loader's name
references; it does not destroy controls or their resources.

### Shared bottom action bars

Every layout automatically receives the widget defaults and the
`action_button` template from `src/ui/layouts/action_bar_theme.xml`. The theme
sets the common bar frame, aspect-aware bottom-left anchor with the shared
1% screen margin, button cells, font, text colors, fill, and relief. A page declares an `ActionBar` and its fixed
actions in its own XML; only runtime-generated actions use the shared template.
`BUTTON_ROW_POS` places that bar so the first button keeps the same 1% corner
margins.
The page must pass `ui_layout_values(ui)` to the loader, because the defaults
reference those values:

```xml
<widget type="ActionBar" name="button_frame">
  <option name="parent" ref="base_frame" />
</widget>
<widget type="ActionButton" name="back_button">
  <option name="parent" ref="button_frame" />
  <option name="text" value="[B] Back" />
  <option name="command" callback="handle_back" />
</widget>
<add parent="button_frame" child="back_button" />
```

The fixed action’s label and callback are therefore explicit in the page
specification. Runtime-generated choices provide `action_bar_parent`,
`button_text`, `button_command`, and `button_args` to the shared template; they
do not supply visual styling or position.

A `<defaults type="...">` element lists options applied to every widget of that
type. A widget cannot override a defaulted option, and a layout cannot declare
a second set of defaults or reuse the `action_button` template name; both raise
`LayoutError`. Change the shared theme to retheme all action bars together. The
main-menu choice grid is a separate layout, not a bottom action bar.

## Supported widget constructors

The loader uses an explicit constructor registry. It currently includes the
DirectGUI controls used in the project (`DirectButton`, `DirectCheckButton`,
`DirectEntry`, `DirectFrame`, `DirectLabel`, `DirectOptionMenu`,
`DirectRadioButton`, and `DirectScrolledFrame`), `OnscreenImage`, the project
controls (`ActionBar`, `ActionButton`, `FittedContentFrame`, `HandCheckButton`,
`HandRadioButton`), and the used `DirectBoxSizer`, `DirectGridSizer`, and
`Viewport3D`. Add a new constructor to the registry in `src/ui/layout.py`
deliberately before referencing it from a layout.

Project controls keep their implementation-specific behavior while accepting
their normal constructor options: `HandCheckButton` and `HandRadioButton`
support transparent image indicators (for example, hand artwork supplied
through `boxImage`), and `ActionBar` provides fixed-size cells anchored to the
visible screen edge. `ActionButton` is a `DirectButton` styled by the shared
theme defaults. These are registered constructors, not special XML syntax.

### Nested 3D viewports

`Viewport3D` is a `DirectFrame`-compatible widget registered by
`src/ui/layout.py`. It owns its texture buffer, camera, texture card, geometry
sync task, and teardown. Put it under a frame with the normal nested `parent`
reference, and provide explicit runtime references for `base` and `scene`:

```xml
<widget type="Viewport3D" name="room_view">
  <option name="parent" ref="art_frame" />
  <option name="base" ref="base_window" />
  <option name="scene" ref="room_root" />
  <option name="fillParent" type="bool" value="true" />
  <option name="pixelHeight" type="int" value="480" />
</widget>
```

`fillParent="true"` copies the parent's `frameSize`, positions the viewport at
the parent's origin, and follows later bound changes. Otherwise, set
`frameSize` and `pos` directly, just as for other widgets. The viewport
recalculates its projected dimensions/aspect as its bounds or transforms
change; `pixelHeight` controls render resolution, not on-screen size.

The viewport supports `lensType="perspective"` with `fieldOfView`, or
`lensType="orthographic"` with `filmHeight`; `near`, `far`, `clearColor`, and
`textureName` are also explicit XML options. Exploration and combat declare
their viewport placement and lens settings in `exploration.xml` and
`combat.xml`, which are loaded separately from the surrounding `matte_menu.xml`
and `combat_page.xml`. Their Python pages still own the 3D world and camera
movement; page teardown calls `Viewport3D.destroy()` to release the output and
camera.

### Fitted text content

`FittedContentFrame` is a transparent nested frame for a group of direct child
controls that should fit within a responsive panel. The layout loader registers
those children, and the frame measures their local bounds and uniformly scales
and positions the group inside the parent's current `frameSize`, with the
configured `fitMargin` (default `0.025`). By default, `fillParent` copies the
parent's bounds; set it to `false` to fit inside the content frame's own bounds
instead. It never enlarges the original content. This is a layout fit, not
clipping: it does not constrain unrelated descendants, and it cannot promise
pixel-level clipping of text or content outside the registered widgets'
measured bounds. It rechecks while active, so changed text, rebuilt party rows,
and resized panels are handled. Call `destroy()` with the page to stop its
geometry task. The shared matte layout uses fitted containers for the party
list and area/status indicator, so matte, camp, and exploration share that
behavior. The paper-page party panel uses the same fitted container when the
list is selectable. Matte, camp, exploration, and the paper pages each have a
bottom-right or side-column scrolled debug panel; Python computes the 1%
margins, golden panel splits, and test-mode debug text.

### Shared 1% content box and paper pages

`src/ui/gui.py` owns the shared screen geometry. `screen_margin(aspect)` is 1%
of screen width. `content_bounds(aspect)` returns the page panel that sits
inside that margin and above the reserved action-bar band, with another 1% gap
under the panel and above the buttons. Cover uses `CONTENT_BOUNDS` from XML.
The intro slideshow frame and the narrative art and text panels fill the same
box; narrative keeps a 1% gap between art and the scrollable text row. Matte,
camp, exploration, and combat keep their own 1% panel splits inside those outer
margins.

Character creation, the character sheet, and item management keep a
`SAFE`-sized sheet in XML. `PaperPage` in `src/ui/pages/paper_page.py` then
scales that sheet uniformly so it sits on the upper-left of the content box
and leaves a right-hand column at least `0.70` units wide. A 1% gap separates
the sheet from that column. The column is split by the golden ratio into a
party panel above a scrolled debug panel.

The shared chrome is `src/ui/layouts/paper_page.xml`. After the page layout
loads, `setup_paper_chrome()` appends that file, places the paper, and fills
the panels:

- Chargen shows a read-only party summary (`Name`, `AC`, `HP`).
- The character sheet and item page show a matte-style selectable party list.
  Clicking a row or pressing the up and down arrows changes the selected
  character. When no party is assigned, those pages list the roster.
- Wounded HP uses the same bold yellow and red highlights as the matte party
  list.
- The debug panel is always created. Its text is filled from the shared UI
  debug buffer only while `test_mode` is on, which currently follows
  `ENABLE_TEST_PAGES`.

Python owns the paper scale, party rows, and debug canvas. XML owns the fixed
panel widgets and the `party_text` and `debug_text` templates.

Main menu, party assignment, delete character, and Test Pages still use their
own `SAFE` or fixed frames rather than `CONTENT_BOUNDS`.

### Scope and limitations

XML covers the registered control tree, literal/typed constructor options,
named references, callback bindings, template structure, and sizer placement.
It is not a general constraint-layout language: there are no XML loops,
conditionals, expressions, arbitrary Python imports, automatic hot reload, or
automatic screen-size design rules. Keep conditions, dynamic collections,
game-state calculations, and page-specific refresh/teardown in Python; expose
only explicit values and handlers to the loader. A constructor must be added to
the explicit registry before XML can use it, and control-specific option
validity still depends on that constructor. `Viewport3D` describes the
rendering widget and its geometry/lens configuration, not the world scene or
gameplay.

Unknown widgets, malformed typed options, unresolved references, invalid
structure, and unbound callbacks raise `LayoutError` during layout construction.

## Migrating another page

1. Add a layout file under `src/ui/layouts/` for the fixed widget tree and
   sizer placement.
2. Keep game rules on the server in `src/rules/`, send player actions as
   requests, and leave page behavior in the page class; register only the
   runtime values and callback methods needed by its layout.
3. Use a template for controls repeated from runtime data instead of creating
   each repeated control directly in Python.
4. Add offscreen tests for widget options, callback arguments, dynamic refresh
   and teardown; manually inspect text, contrast, and responsive geometry at
   supported window sizes because offscreen geometry tests do not replace
   rendered visual review.

All current DirectGUI page trees and the exploration/combat viewport widgets
are described by XML. Shared paper-page chrome is appended from
`paper_page.xml`. Runtime calculations, dynamic data, event handlers,
generated decorative underlines, the combat story label, the search prompt
label, 1% content and paper-page bounds, party rows, test-mode debug text, and
the exploration/combat 3D world scenes remain in Python. The modal
`DramaRollDialog` in `src/ui/drama_roll_dialog.py` is also built in code. The slideshow's timed `CardMaker` artwork also remains
code-owned because it is a timed 3D scene rather than a GUI page tree. The
intro frame that holds those slides uses `make_full_page_frame()`, which is
the same 1% content box.