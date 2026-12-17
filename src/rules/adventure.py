"""Commands and scene data for the first adventure transition."""

from dataclasses import dataclass

from model.game_session import GameSession


DUNGEON_ENTRANCE_ID = "dungeon_entrance"
FIRST_ROOM_ID = "first_room"
ENTER_ROOM_CHOICE = "enter_room"
EXIT_ROOM_CHOICE = "exit_room"
# Room positions are one-based; (1, 1) is the bottom-left 10-foot tile.
FIRST_ROOM_START = (1, 1)


@dataclass(frozen=True)
class AdventureResult:
    """Describe whether a choice was accepted and the scene to display."""

    accepted: bool
    scene: dict[str, object] | None = None


def scene_for_session(session: GameSession) -> dict[str, object]:
    """Build the small scene appropriate to the session's current area."""
    if session.area_id == DUNGEON_ENTRANCE_ID:
        return {
            "pages": [{
                "art": "assets/stone_doorway.png",
                "text": "A stone doorway stands ahead. The first room waits beyond it.",
            }],
            "choices": [{"label": "Enter the room", "value": ENTER_ROOM_CHOICE}],
        }
    if session.area_id == FIRST_ROOM_ID:
        return {
            "pages": [{
                "text": "You step into a quiet stone room. Its dark corners wait to be explored.",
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
        session.area_id = DUNGEON_ENTRANCE_ID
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