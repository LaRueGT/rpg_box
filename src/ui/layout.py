"""Safe XML-driven construction for the project's DirectGUI layouts."""

from pathlib import Path
import re
import xml.etree.ElementTree as ET

from direct.gui import DirectGui
from direct.gui import DirectGuiGlobals as DGG
from direct.gui.DirectOptionMenu import DirectOptionMenu
from direct.gui.OnscreenImage import OnscreenImage
from DirectGuiExtension.DirectBoxSizer import DirectBoxSizer
from DirectGuiExtension.DirectGridSizer import DirectGridSizer
from panda3d.core import TextNode

from ui.gui import (
    ActionBar,
    FittedContentFrame,
    HandCheckButton,
    HandRadioButton,
    action_bar_pos,
    content_bounds,
)
from ui.viewport import Viewport3D


class LayoutError(ValueError):
    """Raised when an XML layout cannot be safely or correctly constructed."""


_WIDGETS = {
    "DirectButton": DirectGui.DirectButton,
    "ActionButton": DirectGui.DirectButton,
    "DirectCheckButton": DirectGui.DirectCheckButton,
    "DirectEntry": DirectGui.DirectEntry,
    "DirectFrame": DirectGui.DirectFrame,
    "DirectLabel": DirectGui.DirectLabel,
    "DirectOptionMenu": DirectOptionMenu,
    "DirectRadioButton": DirectGui.DirectRadioButton,
    "DirectScrolledFrame": DirectGui.DirectScrolledFrame,
    "OnscreenImage": OnscreenImage,
    "ActionBar": ActionBar,
    "DirectBoxSizer": DirectBoxSizer,
    "DirectGridSizer": DirectGridSizer,
    "HandCheckButton": HandCheckButton,
    "HandRadioButton": HandRadioButton,
    "FittedContentFrame": FittedContentFrame,
    "Viewport3D": Viewport3D,
}
_NUMBER = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")
_INTEGER = re.compile(r"^[+-]?\d+$")


def ui_layout_values(ui):
    """Expose the shared GUI theme and common anchors to XML by fixed names."""
    values = {
        "base_frame": ui.base_frame,
        "base_window": ui.base_window,
        "FLAT": DGG.FLAT,
        "HORIZONTAL": DGG.HORIZONTAL,
        "NONE": None,
        "NORMAL": DGG.NORMAL,
        "DISABLED": DGG.DISABLED,
        "LEFT_ALIGN": TextNode.ALeft,
        "CENTER_ALIGN": TextNode.ACenter,
        "RIGHT_ALIGN": TextNode.ARight,
        "WHITE": (1, 1, 1, 1),
        "TRANSPARENT": (0, 0, 0, 0),
        "PANEL_GRAY": (0.25, 0.25, 0.25, 1),
        "ACTION_BUTTON_COLOR": (0.78, 0.58, 0.25, 0.92),
        "ACTION_DISABLED_TEXT": (0.6, 0.6, 0.6, 1),
        "BUTTON_ROW_POS": action_bar_pos(ui.screen_bounds[1]),
        "CONTENT_BOUNDS": content_bounds(ui.screen_bounds[1]),
    }
    for name in (
        "SAFE", "TITLE", "BODY", "SMALL", "BUTTON", "INK", "GOLD",
        "PAPER", "PANEL", "label_font", "selection_font",
    ):
        if hasattr(ui, name):
            values[name] = getattr(ui, name)
    for name in ("TITLE", "BODY", "SMALL", "BUTTON"):
        if hasattr(ui, name):
            values[f"{name}_TEXT_SCALE"] = (getattr(ui, name), getattr(ui, name))
    return values


def _scalar(value):
    value = value.strip()
    lowered = value.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if lowered in ("none", "null"):
        return None
    if _INTEGER.fullmatch(value):
        return int(value)
    if _NUMBER.fullmatch(value):
        return float(value)
    return value


def _sequence(value):
    value = value.strip()
    if len(value) >= 2 and (value[0], value[-1]) in (("(", ")"), ("[", "]")):
        value = value[1:-1]
    if not value.strip():
        return []
    return [_scalar(part) for part in value.split(",")]


class LayoutLoader:
    """Build named DirectGUI widgets from a restricted, typed XML schema.

    Values and handlers are explicitly registered by the calling page. Layout
    files therefore cannot evaluate Python or import constructors dynamically.
    """

    LAYOUT_DIR = Path(__file__).resolve().parent / "layouts"
    THEME_LAYOUT = "action_bar_theme.xml"

    def __init__(self, page, ui, values=None, handlers=None, widget_registry=None):
        self.page = page
        self.ui = ui
        self.values = dict(values or {})
        self.handlers = dict(handlers or {})
        self.widget_registry = dict(_WIDGETS)
        if widget_registry:
            self.widget_registry.update(widget_registry)
        self.widgets = {}
        self.groups = {}
        self.templates = {}

    def load(self, layout_name):
        """Load a layout by a name relative to ``ui/layouts``."""
        path = (self.LAYOUT_DIR / layout_name).resolve()
        if path.parent != self.LAYOUT_DIR.resolve():
            raise LayoutError(f"Layout must be directly inside {self.LAYOUT_DIR}: {layout_name}")
        return self.load_file(path)

    def append_layout(self, layout_name):
        """Add widgets and templates from another layout into the current map."""
        path = (self.LAYOUT_DIR / layout_name).resolve()
        if path.parent != self.LAYOUT_DIR.resolve():
            raise LayoutError(f"Layout must be directly inside {self.LAYOUT_DIR}: {layout_name}")
        try:
            root = ET.parse(path).getroot()
        except (OSError, ET.ParseError) as error:
            raise LayoutError(f"Unable to read layout {path}: {error}") from error
        if root.tag != "layout":
            raise LayoutError("Layout root element must be <layout>")
        for child in root:
            if child.tag == "radio-group":
                name = child.get("name")
                if not name or name in self.groups:
                    raise LayoutError("Radio groups must have unique non-empty names")
                self.groups[name] = []
            elif child.tag == "template":
                name = child.get("name")
                if not name or name in self.templates:
                    raise LayoutError("Templates must have unique non-empty names")
                if not any(item.tag == "widget" for item in child):
                    raise LayoutError(f"Template {name!r} must contain at least one widget")
                self.templates[name] = child
            elif child.tag == "defaults":
                widget_type = child.get("type")
                if not widget_type or widget_type in self.widget_defaults:
                    raise LayoutError("Widget defaults must have unique non-empty types")
                self.widget_defaults[widget_type] = child.findall("option")
            elif child.tag not in ("widget", "add"):
                raise LayoutError(f"Unsupported layout element <{child.tag}>")
        names = dict(self.widgets)
        for child in root:
            if child.tag == "widget":
                self._build_widget(child, self.values, names)
        for child in root:
            if child.tag == "add":
                self._add_item(child, self.values, names, names)
        return self.widgets

    def load_file(self, path):
        try:
            root = ET.parse(path).getroot()
        except (OSError, ET.ParseError) as error:
            raise LayoutError(f"Unable to read layout {path}: {error}") from error
        include_theme = Path(path).resolve() != (self.LAYOUT_DIR / self.THEME_LAYOUT).resolve()
        return self._load_root(root, include_theme=include_theme)

    def load_xml(self, xml_text):
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError as error:
            raise LayoutError(f"Invalid layout XML: {error}") from error
        return self._load_root(root)

    def _load_root(self, root, include_theme=True):
        if root.tag != "layout":
            raise LayoutError("Layout root element must be <layout>")
        if include_theme:
            theme_path = self.LAYOUT_DIR / self.THEME_LAYOUT
            try:
                theme = ET.parse(theme_path).getroot()
            except (OSError, ET.ParseError) as error:
                raise LayoutError(f"Unable to read shared action-bar theme {theme_path}: {error}") from error
            for child in theme:
                root.insert(0, child)
        self.widgets = {}
        self.groups = {}
        self.templates = {}
        self.widget_defaults = {}
        for child in root:
            if child.tag == "radio-group":
                name = child.get("name")
                if not name or name in self.groups:
                    raise LayoutError("Radio groups must have unique non-empty names")
                self.groups[name] = []
            elif child.tag == "template":
                name = child.get("name")
                if not name or name in self.templates:
                    raise LayoutError("Templates must have unique non-empty names")
                if not any(item.tag == "widget" for item in child):
                    raise LayoutError(f"Template {name!r} must contain at least one widget")
                self.templates[name] = child
            elif child.tag == "defaults":
                widget_type = child.get("type")
                if not widget_type or widget_type in self.widget_defaults:
                    raise LayoutError("Widget defaults must have unique non-empty types")
                self.widget_defaults[widget_type] = child.findall("option")
            elif child.tag not in ("widget", "add"):
                raise LayoutError(f"Unsupported layout element <{child.tag}>")

        for child in root:
            if child.tag == "widget":
                self._build_widget(child, self.values, self.widgets)
        for child in root:
            if child.tag == "add":
                self._add_item(child, self.values, self.widgets, self.widgets)
        return self.widgets

    def _build_widget(self, element, values, names, inherited_parent=None, prefix=None):
        widget_type = element.get("type")
        local_name = element.get("name")
        if not widget_type or widget_type not in self.widget_registry:
            raise LayoutError(f"Unknown or missing widget type {widget_type!r}")
        if not local_name:
            raise LayoutError(f"{widget_type} widgets must have a name")
        name = f"{prefix}.{local_name}" if prefix else local_name
        if local_name in names or name in self.widgets:
            raise LayoutError(f"Duplicate widget name {name!r}")

        options = {}
        for option in self.widget_defaults.get(widget_type, ()):
            option_name = option.get("name")
            if not option_name:
                raise LayoutError(f"Defaults for {widget_type!r} contain an unnamed option")
            options[option_name] = self._option_value(option, values, names)
        for option in element.findall("option"):
            option_name = option.get("name")
            if not option_name or option_name in options:
                raise LayoutError(f"Widget {name!r} has a missing or duplicate option name")
            options[option_name] = self._option_value(option, values, names)

        if "parent" not in options and inherited_parent is not None:
            options["parent"] = inherited_parent
        group_name = element.get("radio-group")
        if group_name:
            if group_name not in self.groups:
                raise LayoutError(f"Widget {name!r} uses unknown radio group {group_name!r}")
            if "others" in options:
                raise LayoutError(f"Widget {name!r} cannot specify both radio-group and others")
            options["others"] = self.groups[group_name]

        try:
            widget = self.widget_registry[widget_type](**options)
        except (TypeError, ValueError) as error:
            raise LayoutError(f"Could not create {widget_type} widget {name!r}: {error}") from error
        parent = options.get("parent")
        if isinstance(parent, FittedContentFrame):
            parent.register_content_widget(widget)
        if (
            "frameSize" in options
            and options["frameSize"] is not None
            and isinstance(widget, DirectGui.DirectFrame)
        ):
            widget["frameSize"] = options["frameSize"]
        names[local_name] = widget
        self.widgets[name] = widget

        for child in element:
            if child.tag == "widget":
                self._build_widget(child, values, names, widget, prefix)
            elif child.tag != "option":
                raise LayoutError(f"Unsupported element <{child.tag}> inside widget {name!r}")
        return widget

    def _option_value(self, option, values, names):
        if option.get("callback") is not None:
            if any(key in option.attrib for key in ("ref", "type", "value")):
                raise LayoutError("Callback options may only use the callback attribute")
            callback_name = option.get("callback")
            callback = self.handlers.get(callback_name)
            if not callable(callback):
                raise LayoutError(f"Unknown or non-callable handler {callback_name!r}")
            return callback
        if option.get("ref") is not None:
            if "value" in option.attrib or "type" in option.attrib:
                raise LayoutError("Reference options may only use the ref attribute")
            return self._resolve(option.get("ref"), values, names)

        value_type = option.get("type", "str")
        value = option.get("value", option.text or "")
        try:
            if value_type == "str":
                return value
            if value_type == "bool":
                if value.strip().lower() not in ("true", "false"):
                    raise ValueError("expected true or false")
                return value.strip().lower() == "true"
            if value_type == "int":
                return int(value.strip())
            if value_type == "float":
                return float(value.strip())
            if value_type == "none":
                if value.strip():
                    raise ValueError("none options do not accept a value")
                return None
            if value_type == "tuple":
                return tuple(_sequence(value))
            if value_type == "list":
                return _sequence(value)
        except ValueError as error:
            raise LayoutError(f"Invalid {value_type} value {value!r}: {error}") from error
        raise LayoutError(f"Unsupported option type {value_type!r}")

    def _resolve(self, reference, values, names):
        if reference.startswith("group."):
            group_name = reference[6:]
            if group_name in self.groups:
                return self.groups[group_name]
        if reference in names:
            return names[reference]
        if reference in self.widgets:
            return self.widgets[reference]
        if reference in values:
            return values[reference]
        if reference in self.values:
            return self.values[reference]
        raise LayoutError(f"Unknown layout reference {reference!r}")

    def _add_item(self, element, values, names, created):
        parent_ref = element.get("parent")
        child_ref = element.get("child")
        if not parent_ref or not child_ref:
            raise LayoutError("<add> requires parent and child references")
        parent = self._resolve(parent_ref, values, names)
        child = self._resolve(child_ref, values, names)
        row = self._add_coordinate(element, "row", values)
        column = self._add_coordinate(element, "column", values)
        if (row is None) != (column is None):
            raise LayoutError("<add> requires both row and column coordinates")
        if row is None:
            parent.addItem(child)
        else:
            parent.addItem(child, row, column)

    def _add_coordinate(self, element, name, values):
        literal = element.get(name)
        reference = element.get(f"{name}-ref")
        if literal is not None and reference is not None:
            raise LayoutError(f"<add> cannot combine {name} and {name}-ref")
        if reference is not None:
            value = self._resolve(reference, values, {})
        elif literal is not None:
            value = _scalar(literal)
        else:
            return None
        if not isinstance(value, int):
            raise LayoutError(f"<add> {name} coordinate must be an integer")
        return value

    def instantiate_template(self, template_name, instance_name, values=None, overrides=None):
        """Build a named template with explicit runtime data and option overrides."""
        if template_name not in self.templates:
            raise LayoutError(f"Unknown template {template_name!r}")
        if not instance_name or any(name.startswith(f"{instance_name}.") for name in self.widgets):
            raise LayoutError(f"Duplicate or empty template instance name {instance_name!r}")
        template_values = dict(values or {})
        created = {}
        local_names = {}
        template = self.templates[template_name]
        widget_elements = [child for child in template if child.tag == "widget"]
        for element in widget_elements:
            local_name = element.get("name")
            if local_name in local_names:
                raise LayoutError(f"Duplicate widget name {local_name!r} in template {template_name!r}")
            self._build_widget(element, template_values, local_names, prefix=instance_name)
            created[f"{instance_name}.{local_name}"] = self.widgets[f"{instance_name}.{local_name}"]

        for local_name, options in (overrides or {}).items():
            if local_name not in local_names or not isinstance(options, dict):
                raise LayoutError(f"Invalid override for template widget {local_name!r}")
            local_names[local_name].configure(**options)

        combined_names = dict(self.widgets)
        combined_names.update(local_names)
        for child in template:
            if child.tag == "add":
                self._add_item(child, template_values, combined_names, created)
            elif child.tag != "widget":
                raise LayoutError(f"Unsupported element <{child.tag}> in template {template_name!r}")
        return created

    def forget_instance(self, instance_name):
        """Drop names for a template instance after its owning page disposes it."""
        prefix = f"{instance_name}."
        for name in tuple(self.widgets):
            if name.startswith(prefix):
                del self.widgets[name]