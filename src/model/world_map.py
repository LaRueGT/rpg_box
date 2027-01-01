"""Presentation-neutral definitions for cell-based exploration maps."""

from dataclasses import dataclass
import json
import math
from pathlib import Path


DIRECTION_OFFSETS = {
    "north": (0, 1),
    "east": (1, 0),
    "south": (0, -1),
    "west": (-1, 0),
}
OPPOSITE_DIRECTIONS = {
    "north": "south",
    "east": "west",
    "south": "north",
    "west": "east",
}
BOUNDARY_TYPES = frozenset(("wall", "open", "doorway"))
FIRST_ROOM_MAP_PATH = Path(__file__).resolve().parents[2] / "data" / "maps" / "first_room.json"
TACTICAL_SQUARES_PER_CELL = 3
OBJECT_SQUARE_CENTER = TACTICAL_SQUARES_PER_CELL // 2


@dataclass(frozen=True)
class SearchDiscovery:
    encounter_id: str
    chance: float = 1.0
    repeat: bool = False


@dataclass(frozen=True)
class Boundary:
    """Describe one side of a cell."""

    kind: str
    id: str | None = None
    target_area_id: str | None = None
    encounter_id: str | None = None
    search: SearchDiscovery | None = None

    @property
    def is_traversable(self) -> bool:
        return self.kind != "wall"


@dataclass(frozen=True)
class MapObject:
    """A model placed on one square of a cell's 3×3 combat grid."""

    id: str
    model: str
    x: int = OBJECT_SQUARE_CENTER
    y: int = OBJECT_SQUARE_CENTER
    search_label: str | None = None
    search: SearchDiscovery | None = None


@dataclass(frozen=True)
class MapCell:
    """A walkable map location and its authored content identifiers."""

    id: int
    x: int
    y: int
    description: str
    boundaries: dict[str, Boundary]
    encounter_id: str | None = None
    event_ids: tuple[str, ...] = ()
    objects: tuple[MapObject, ...] = ()
    floor_search: SearchDiscovery | None = None
    safe_rest: bool = False

    @property
    def position(self) -> tuple[int, int]:
        return self.x, self.y


@dataclass(frozen=True)
class WorldMap:
    """An immutable collection of walkable cells and their boundaries."""

    id: str
    name: str
    cell_size_feet: int
    start_position: tuple[int, int]
    start_facing: str
    cells: tuple[MapCell, ...]

    def cell_at(self, position: tuple[int, int]) -> MapCell | None:
        return next((cell for cell in self.cells if cell.position == position), None)

    def boundary_at(self, position: tuple[int, int], direction: str) -> Boundary | None:
        # Tactical combat subcells must resolve their outer edges through this map boundary.
        cell = self.cell_at(position)
        return cell.boundaries.get(direction) if cell is not None else None

    @property
    def bounds(self) -> tuple[int, int, int, int]:
        """Return inclusive coordinate bounds as min-x, max-x, min-y, max-y."""
        return (
            min(cell.x for cell in self.cells),
            max(cell.x for cell in self.cells),
            min(cell.y for cell in self.cells),
            max(cell.y for cell in self.cells),
        )


def _required_string(value, field_name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value


def _required_integer(value, field_name):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field_name} must be an integer")
    return value


def _optional_identifier(value, field_name):
    if value is None:
        return None
    return _required_string(value, field_name)


def _parse_search(raw, field_name):
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError(f"{field_name} must be an object")
    encounter_id = _required_string(raw.get("encounter_id"), f"{field_name}.encounter_id")
    chance = raw.get("chance", 1.0)
    if isinstance(chance, bool) or not isinstance(chance, (int, float)) or not math.isfinite(chance) or not 0 <= chance <= 1:
        raise ValueError(f"{field_name}.chance must be between 0 and 1")
    repeat = raw.get("repeat", False)
    if type(repeat) is not bool:
        raise ValueError(f"{field_name}.repeat must be boolean")
    return SearchDiscovery(encounter_id, chance, repeat)


def _parse_boundary(raw_boundary, field_name):
    if not isinstance(raw_boundary, dict):
        raise ValueError(f"{field_name} must be an object")
    kind = _required_string(raw_boundary.get("type"), f"{field_name}.type")
    if kind not in BOUNDARY_TYPES:
        raise ValueError(f"{field_name}.type must be one of {sorted(BOUNDARY_TYPES)}")
    boundary_id = _optional_identifier(raw_boundary.get("id"), f"{field_name}.id")
    target_area_id = _optional_identifier(
        raw_boundary.get("target_area_id"), f"{field_name}.target_area_id"
    )
    if kind != "doorway" and target_area_id is not None:
        raise ValueError(f"{field_name}.target_area_id is only valid for a doorway")
    encounter_id = _optional_identifier(raw_boundary.get("encounter_id"), f"{field_name}.encounter_id")
    if kind != "doorway" and encounter_id is not None:
        raise ValueError(f"{field_name}.encounter_id is only valid for a doorway")
    search = _parse_search(raw_boundary.get("search"), f"{field_name}.search")
    if search is not None and kind != "wall":
        raise ValueError(f"{field_name}.search is only valid for a wall")
    return Boundary(kind=kind, id=boundary_id, target_area_id=target_area_id, encounter_id=encounter_id, search=search)


def load_world_map(path=FIRST_ROOM_MAP_PATH) -> WorldMap:
    """Load and validate a JSON world map."""
    with Path(path).open(encoding="utf-8") as source:
        raw_map = json.load(source)
    if not isinstance(raw_map, dict):
        raise ValueError("map definition must be an object")

    map_id = _required_string(raw_map.get("id"), "map.id")
    name = _required_string(raw_map.get("name"), "map.name")
    cell_size = _required_integer(raw_map.get("cell_size_feet"), "map.cell_size_feet")
    if cell_size != 10:
        raise ValueError("map.cell_size_feet must be 10")

    raw_start = raw_map.get("start")
    if not isinstance(raw_start, dict):
        raise ValueError("map.start must be an object")
    start_position = (
        _required_integer(raw_start.get("x"), "map.start.x"),
        _required_integer(raw_start.get("y"), "map.start.y"),
    )
    start_facing = _required_string(raw_start.get("facing"), "map.start.facing")
    if start_facing not in DIRECTION_OFFSETS:
        raise ValueError("map.start.facing must be a compass direction")

    raw_cells = raw_map.get("cells")
    if not isinstance(raw_cells, list) or not raw_cells:
        raise ValueError("map.cells must be a non-empty list")

    cells = []
    cell_ids = set()
    positions = set()
    for index, raw_cell in enumerate(raw_cells):
        field_name = f"map.cells[{index}]"
        if not isinstance(raw_cell, dict):
            raise ValueError(f"{field_name} must be an object")
        cell_id = _required_integer(raw_cell.get("id"), f"{field_name}.id")
        if cell_id < 1:
            raise ValueError(f"{field_name}.id must be positive")
        if cell_id in cell_ids:
            raise ValueError(f"duplicate cell id: {cell_id}")
        cell_ids.add(cell_id)

        x = _required_integer(raw_cell.get("x"), f"{field_name}.x")
        y = _required_integer(raw_cell.get("y"), f"{field_name}.y")
        if x < 1 or y < 1:
            raise ValueError(f"{field_name} coordinates must be one-based positive integers")
        position = (x, y)
        if position in positions:
            raise ValueError(f"duplicate cell coordinates: {position}")
        positions.add(position)

        description = raw_cell.get("description")
        if not isinstance(description, str):
            raise ValueError(f"{field_name}.description must be a string")
        raw_boundaries = raw_cell.get("boundaries")
        if not isinstance(raw_boundaries, dict) or set(raw_boundaries) != set(DIRECTION_OFFSETS):
            raise ValueError(f"{field_name}.boundaries must define north, east, south, and west")
        boundaries = {
            direction: _parse_boundary(raw_boundaries[direction], f"{field_name}.boundaries.{direction}")
            for direction in DIRECTION_OFFSETS
        }

        encounter_id = _optional_identifier(
            raw_cell.get("encounter_id"), f"{field_name}.encounter_id"
        )
        event_ids = raw_cell.get("event_ids", [])
        if not isinstance(event_ids, list):
            raise ValueError(f"{field_name}.event_ids must be a list")
        event_ids = tuple(
            _required_string(event_id, f"{field_name}.event_ids[{event_index}]")
            for event_index, event_id in enumerate(event_ids)
        )
        if len(set(event_ids)) != len(event_ids):
            raise ValueError(f"{field_name}.event_ids must be unique")

        raw_objects = raw_cell.get("objects", [])
        if not isinstance(raw_objects, list):
            raise ValueError(f"{field_name}.objects must be a list")
        objects = []
        object_ids = set()
        for object_index, raw_object in enumerate(raw_objects):
            object_field = f"{field_name}.objects[{object_index}]"
            if not isinstance(raw_object, dict):
                raise ValueError(f"{object_field} must be an object")
            object_id = _required_string(raw_object.get("id"), f"{object_field}.id")
            if object_id in object_ids or object_id in ("floor", "wall"):
                raise ValueError(f"{object_field}.id must be unique and not reserved")
            object_ids.add(object_id)
            model = _required_string(raw_object.get("model"), f"{object_field}.model")
            if "/" in model or "\\" in model or model in (".", "..") or not model.endswith(".egg"):
                raise ValueError(f"{object_field}.model must be an .egg filename")
            search_label = _optional_identifier(raw_object.get("search_label"), f"{object_field}.search_label")
            search = _parse_search(raw_object.get("search"), f"{object_field}.search")
            if search is not None and search_label is None:
                raise ValueError(f"{object_field}.search requires search_label")
            square_x = raw_object.get("x", OBJECT_SQUARE_CENTER)
            square_y = raw_object.get("y", OBJECT_SQUARE_CENTER)
            square_x = _required_integer(square_x, f"{object_field}.x")
            square_y = _required_integer(square_y, f"{object_field}.y")
            if not 0 <= square_x < TACTICAL_SQUARES_PER_CELL or not 0 <= square_y < TACTICAL_SQUARES_PER_CELL:
                raise ValueError(
                    f"{object_field} coordinates must be 0, 1, or 2 on the cell's 3×3 grid"
                )
            objects.append(MapObject(
                id=object_id, model=model, x=square_x, y=square_y,
                search_label=search_label, search=search,
            ))

        safe_rest = raw_cell.get("safe_rest", False)
        if type(safe_rest) is not bool:
            raise ValueError(f"{field_name}.safe_rest must be boolean")

        cells.append(MapCell(
            id=cell_id, x=x, y=y, description=description,
            boundaries=boundaries, encounter_id=encounter_id, event_ids=event_ids,
            objects=tuple(objects), floor_search=_parse_search(raw_cell.get("floor_search"), f"{field_name}.floor_search"),
            safe_rest=safe_rest,
        ))

    world_map = WorldMap(
        id=map_id, name=name, cell_size_feet=cell_size,
        start_position=start_position, start_facing=start_facing, cells=tuple(cells),
    )
    cells_by_position = {cell.position: cell for cell in world_map.cells}
    if world_map.cell_at(start_position) is None:
        raise ValueError(f"map.start position is not a cell: {start_position}")

    for cell in world_map.cells:
        for direction, (dx, dy) in DIRECTION_OFFSETS.items():
            boundary = cell.boundaries[direction]
            neighbor = cells_by_position.get((cell.x + dx, cell.y + dy))
            if neighbor is None:
                if boundary.kind == "open":
                    raise ValueError(
                        f"cell {cell.id} {direction} boundary opens into a missing cell"
                    )
                if boundary.kind == "doorway" and boundary.target_area_id is None:
                    raise ValueError(
                        f"cell {cell.id} {direction} exterior doorway needs target_area_id"
                    )
            else:
                opposite = neighbor.boundaries[OPPOSITE_DIRECTIONS[direction]]
                if boundary != opposite:
                    raise ValueError(
                        f"cell {cell.id} {direction} boundary does not match "
                        f"cell {neighbor.id} {OPPOSITE_DIRECTIONS[direction]}"
                    )
                if boundary.target_area_id is not None:
                    raise ValueError("interior boundaries cannot target another area")

    return world_map