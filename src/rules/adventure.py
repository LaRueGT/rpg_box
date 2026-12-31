"""Commands and scene data for the first adventure transition."""

from dataclasses import dataclass

from model.game_session import GameSession
from model.world_map import (
    DIRECTION_OFFSETS,
    FIRST_ROOM_MAP_PATH,
    WorldMap,
    load_world_map,
)
from rules import dice, encounter_rules, time_rules


DUNGEON_ENTRANCE_ID = "dungeon_entrance"
FIRST_ROOM_ID = "first_room"
ENTRANCE_DOOR_ENCOUNTER_ID = "entrance_door"
ENTER_ROOM_CHOICE = "enter_room"
EXIT_ROOM_CHOICE = "exit_room"
FIRST_ROOM_MAP: WorldMap = load_world_map(FIRST_ROOM_MAP_PATH)
# Map positions are one-based; (1, 1) is the bottom-left 10-foot tile.
FIRST_ROOM_START = FIRST_ROOM_MAP.start_position
FACING_ORDER = tuple(DIRECTION_OFFSETS)


@dataclass(frozen=True)
class AdventureResult:
    """Describe whether a choice was accepted and the scene to display."""

    accepted: bool
    scene: dict[str, object] | None = None


@dataclass(frozen=True)
class MovementResult:
    """Report a successful cell move or an available exterior doorway."""

    moved: bool = False
    exit_area_id: str | None = None
    encounter_id: str | None = None


@dataclass(frozen=True)
class SearchResult:
    accepted: bool
    encounter_id: str | None = None


def map_for_session(session: GameSession) -> WorldMap | None:
    """Return the explorable map for the session's area, if it has one."""
    return FIRST_ROOM_MAP if session.area_id == FIRST_ROOM_ID else None


def search_options(session: GameSession) -> list[tuple[str, str]]:
    """List search targets in the current cell, including the facing wall."""
    cell = (
        FIRST_ROOM_MAP.cell_at(session.position)
        if session.area_id == FIRST_ROOM_ID
        else None
    )
    if cell is None:
        return []
    options = [("Floor", "floor")]
    boundary = cell.boundaries.get(session.facing)
    if boundary is not None and boundary.kind == "wall":
        options.append(("Wall", "wall"))
    options.extend(
        (obj.search_label, obj.id)
        for obj in cell.objects
        if obj.search_label is not None
    )
    return options


def search(session: GameSession, value: object) -> SearchResult:
    """Search an available target, spending ten minutes even when nothing is found."""
    if session.active_encounter_id is not None or not any(
        value == option for _, option in search_options(session)
    ):
        return SearchResult(False)
    cell = FIRST_ROOM_MAP.cell_at(session.position)
    if value == "floor":
        discovery = cell.floor_search
    elif value == "wall":
        discovery = cell.boundaries[session.facing].search
    else:
        discovery = next(obj.search for obj in cell.objects if obj.id == value)
    time_rules.advance_time(session, time_rules.TURN)
    if discovery is None or not dice.check_chance(discovery.chance):
        return SearchResult(True)
    encounter = encounter_rules.enter_encounter(
        session, discovery.encounter_id, allow_completed=discovery.repeat
    )
    return SearchResult(True, encounter.id if encounter else None)


def scene_for_session(session: GameSession) -> dict[str, object]:
    """Build the small scene appropriate to the session's current area."""
    if session.area_id == DUNGEON_ENTRANCE_ID:
        scene = {
            "pages": [
                {
                    "art": "assets/scenes/stone_doorway.png",
                    "text": "A stone doorway stands ahead. The first room waits beyond it.",
                }
            ],
            "choices": [{"label": "Enter the room", "value": ENTER_ROOM_CHOICE}],
        }
    elif session.area_id == FIRST_ROOM_ID:
        cell = FIRST_ROOM_MAP.cell_at(session.position)
        scene = {
            "pages": [
                {
                    "text": cell.description
                    if cell is not None
                    else "You are in the first room.",
                }
            ],
            "choices": [],
        }
    else:
        scene = {
            "pages": [{"text": f"You are in {session.area_id.replace('_', ' ')}."}],
            "choices": [],
        }
    if session.encounter_report:
        scene["pages"][0]["text"] += "\n" + session.encounter_report
    return scene


def apply_choice(session: GameSession, choice: object) -> AdventureResult:
    """Apply a supported scene choice, leaving state unchanged otherwise."""
    if choice == EXIT_ROOM_CHOICE and session.area_id == FIRST_ROOM_ID:
        exit_area_id = next(
            (
                boundary.target_area_id
                for cell in FIRST_ROOM_MAP.cells
                for boundary in cell.boundaries.values()
                if boundary.kind == "doorway" and boundary.target_area_id is not None
            ),
            None,
        )
        if exit_area_id is None:
            return AdventureResult(accepted=False)
        session.area_id = exit_area_id
        session.position = (0, 0)
        session.facing = "north"
        return AdventureResult(accepted=True, scene=scene_for_session(session))
    if choice != ENTER_ROOM_CHOICE or session.area_id != DUNGEON_ENTRANCE_ID:
        return AdventureResult(accepted=False)

    session.area_id = FIRST_ROOM_ID
    session.position = FIRST_ROOM_START
    session.facing = FIRST_ROOM_MAP.start_facing
    session.event_flags["first_room_entered"] = True
    return AdventureResult(accepted=True, scene=scene_for_session(session))


def turn(session: GameSession, offset: int) -> bool:
    """Turn freely by a quarter turn left, right, or around during exploration."""
    if (
        session.area_id != FIRST_ROOM_ID
        or session.active_encounter_id is not None
        or session.facing not in FACING_ORDER
        or offset not in (-1, 1, 2)
    ):
        return False
    index = FACING_ORDER.index(session.facing)
    session.facing = FACING_ORDER[(index + offset) % len(FACING_ORDER)]
    return True


def exit_ahead(session: GameSession) -> str | None:
    """Return the area beyond a faced exterior doorway that has no encounter."""
    world_map = map_for_session(session)
    if (
        world_map is None
        or session.active_encounter_id is not None
        or session.facing not in DIRECTION_OFFSETS
    ):
        return None
    boundary = world_map.boundary_at(session.position, session.facing)
    if boundary is None or boundary.kind != "doorway" or boundary.encounter_id is not None:
        return None
    dx, dy = DIRECTION_OFFSETS[session.facing]
    if world_map.cell_at((session.position[0] + dx, session.position[1] + dy)) is not None:
        return None
    return boundary.target_area_id


def move_forward(session: GameSession) -> MovementResult:
    """Move one cell in the facing direction or report a map exit doorway."""
    if session.area_id != FIRST_ROOM_ID or session.facing not in DIRECTION_OFFSETS:
        return MovementResult()
    if session.active_encounter_id is not None:
        return MovementResult()

    boundary = FIRST_ROOM_MAP.boundary_at(session.position, session.facing)
    if boundary is None:
        return MovementResult()
    dx, dy = DIRECTION_OFFSETS[session.facing]
    next_position = (session.position[0] + dx, session.position[1] + dy)
    next_cell = FIRST_ROOM_MAP.cell_at(next_position)
    if next_cell is not None:
        if boundary.is_traversable:
            speed = min(
                (member.movement_rate for member in session.party.members), default=120
            )
            if speed <= 0:
                return MovementResult()
            time_rules.advance_time(
                session,
                time_rules.movement_seconds(FIRST_ROOM_MAP.cell_size_feet, speed),
            )
            session.encounter_report = ""
            session.position = next_position
            encounter = encounter_rules.enter_encounter(session, next_cell.encounter_id)
            return MovementResult(
                moved=True, encounter_id=encounter.id if encounter else None
            )
        return MovementResult()
    if boundary.kind == "doorway":
        encounter_id = boundary.encounter_id
        if encounter_id is not None:
            encounter = encounter_rules.enter_encounter(session, encounter_id)
            return (
                MovementResult(
                    exit_area_id=boundary.target_area_id, encounter_id=encounter.id
                )
                if encounter
                else MovementResult()
            )
        return MovementResult(exit_area_id=boundary.target_area_id)
    return MovementResult()
