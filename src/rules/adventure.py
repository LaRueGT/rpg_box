"""Commands and scene data for the first adventure transition."""

from dataclasses import dataclass

from model.game_session import GameSession
from model.world_map import DIRECTION_OFFSETS, FIRST_ROOM_MAP_PATH, WorldMap, load_world_map
from rules import encounters


DUNGEON_ENTRANCE_ID = "dungeon_entrance"
FIRST_ROOM_ID = "first_room"
ENTRANCE_DOOR_ENCOUNTER_ID = "entrance_door"
ENTER_ROOM_CHOICE = "enter_room"
EXIT_ROOM_CHOICE = "exit_room"
FIRST_ROOM_MAP: WorldMap = load_world_map(FIRST_ROOM_MAP_PATH)
# Map positions are one-based; (1, 1) is the bottom-left 10-foot tile.
FIRST_ROOM_START = FIRST_ROOM_MAP.start_position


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


def scene_for_session(session: GameSession) -> dict[str, object]:
    """Build the small scene appropriate to the session's current area."""
    if session.area_id == DUNGEON_ENTRANCE_ID:
        return {
            "pages": [{
                "art": "assets/scenes/stone_doorway.png",
                "text": "A stone doorway stands ahead. The first room waits beyond it.",
            }],
            "choices": [{"label": "Enter the room", "value": ENTER_ROOM_CHOICE}],
        }
    if session.area_id == FIRST_ROOM_ID:
        cell = FIRST_ROOM_MAP.cell_at(session.position)
        return {
            "pages": [{
                "text": cell.description if cell is not None else "You are in the first room.",
            }],
            "choices": [],
        }
    return {
        "pages": [{"text": f"You are in {session.area_id.replace('_', ' ')}."}],
        "choices": [],
    }


def apply_choice(session: GameSession, choice: object) -> AdventureResult:
    """Apply a supported scene choice, leaving state unchanged otherwise."""
    if choice == EXIT_ROOM_CHOICE and session.area_id == FIRST_ROOM_ID:
        exit_area_id = next((
            boundary.target_area_id
            for cell in FIRST_ROOM_MAP.cells
            for boundary in cell.boundaries.values()
            if boundary.kind == "doorway" and boundary.target_area_id is not None
        ), None)
        if exit_area_id is None:
            return AdventureResult(accepted=False)
        session.area_id = exit_area_id
        session.position = (0, 0)
        session.facing = "north"
        return AdventureResult(accepted=True, scene=scene_for_session(session))
    if (
        choice != ENTER_ROOM_CHOICE
        or session.area_id != DUNGEON_ENTRANCE_ID
    ):
        return AdventureResult(accepted=False)

    session.area_id = FIRST_ROOM_ID
    session.position = FIRST_ROOM_START
    session.facing = "north"
    session.event_flags["first_room_entered"] = True
    return AdventureResult(accepted=True, scene=scene_for_session(session))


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
            session.position = next_position
            encounter = encounters.enter_encounter(session, next_cell.encounter_id)
            return MovementResult(moved=True, encounter_id=encounter.id if encounter else None)
        return MovementResult()
    if boundary.kind == "doorway":
        encounter_id = boundary.encounter_id
        if encounter_id is not None:
            encounter = encounters.enter_encounter(session, encounter_id)
            return MovementResult(exit_area_id=boundary.target_area_id,
                                  encounter_id=encounter.id) if encounter else MovementResult()
        return MovementResult(exit_area_id=boundary.target_area_id)
    return MovementResult()