"""What a client may ask the server to do.

Requests state intent only. The server decides the outcome, and it takes the
sender's identity from the connection, so no request carries a player ID.
"""

from dataclasses import dataclass
from typing import ClassVar, Literal

from protocol import codec
from protocol.codec import ProtocolError


REQUEST_TYPES: dict[str, type["Request"]] = {}


class Request:
    """Base for every request; subclasses register under their `TYPE`."""

    TYPE: ClassVar[str]

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        if cls.TYPE in REQUEST_TYPES:
            raise TypeError(f"duplicate request type: {cls.TYPE}")
        REQUEST_TYPES[cls.TYPE] = cls


@dataclass(frozen=True)
class GetState(Request):
    """Ask for the current adventure state."""

    TYPE = "get_state"


@dataclass(frozen=True)
class GetMap(Request):
    """Ask for the visible layout of the current area."""

    TYPE = "get_map"


@dataclass(frozen=True)
class BeginAdventure(Request):
    """Start the adventure or resume it where it stopped."""

    TYPE = "begin_adventure"


@dataclass(frozen=True)
class ChooseSceneOption(Request):
    """Pick one of the choices offered by the current scene."""

    TYPE = "choose_scene_option"
    choice: str


@dataclass(frozen=True)
class MoveForward(Request):
    TYPE = "move_forward"


@dataclass(frozen=True)
class Turn(Request):
    TYPE = "turn"
    direction: Literal["left", "right", "around"]


@dataclass(frozen=True)
class Search(Request):
    TYPE = "search"
    target: str


@dataclass(frozen=True)
class LeaveArea(Request):
    """Walk out through the doorway the party is facing."""

    TYPE = "leave_area"


@dataclass(frozen=True)
class ChooseEncounterOption(Request):
    TYPE = "choose_encounter_option"
    encounter_id: str
    choice: str


@dataclass(frozen=True)
class RollDrama(Request):
    TYPE = "roll_drama"
    encounter_id: str


@dataclass(frozen=True)
class CompleteDrama(Request):
    TYPE = "complete_drama"
    encounter_id: str


@dataclass(frozen=True)
class MakeCamp(Request):
    TYPE = "make_camp"


@dataclass(frozen=True)
class Rest(Request):
    TYPE = "rest"


@dataclass(frozen=True)
class BreakCamp(Request):
    TYPE = "break_camp"


@dataclass(frozen=True)
class FinishDistribution(Request):
    """Leave the treasure or shop screen."""

    TYPE = "finish_distribution"


@dataclass(frozen=True)
class TakeItem(Request):
    """Pick up an item from the treasure or other free items on offer."""

    TYPE = "take_item"
    character_id: str
    item_id: str


@dataclass(frozen=True)
class EquipItem(Request):
    TYPE = "equip_item"
    character_id: str
    item_id: str


@dataclass(frozen=True)
class DropItem(Request):
    TYPE = "drop_item"
    character_id: str
    item_id: str


@dataclass(frozen=True)
class GiveItem(Request):
    TYPE = "give_item"
    character_id: str
    item_id: str
    recipient_id: str


@dataclass(frozen=True)
class BuyItem(Request):
    TYPE = "buy_item"
    character_id: str
    item_id: str


@dataclass(frozen=True)
class SellItem(Request):
    TYPE = "sell_item"
    character_id: str
    item_id: str


@dataclass(frozen=True)
class AppraiseItem(Request):
    TYPE = "appraise_item"
    character_id: str
    item_id: str


@dataclass(frozen=True)
class PoolParty(Request):
    """Gather the party's wealth; in a shop it goes to `character_id`."""

    TYPE = "pool_party"
    character_id: str | None = None


@dataclass(frozen=True)
class ShareGold(Request):
    TYPE = "share_gold"


@dataclass(frozen=True)
class AssignParty(Request):
    """Replace the active party with these roster characters."""

    TYPE = "assign_party"
    character_ids: tuple[str, ...]


@dataclass(frozen=True)
class DeleteCharacters(Request):
    TYPE = "delete_characters"
    character_ids: tuple[str, ...]


@dataclass(frozen=True)
class GetCharacterSheets(Request):
    TYPE = "get_character_sheets"
    group: Literal["roster", "party"] = "roster"


@dataclass(frozen=True)
class StartCreation(Request):
    """Begin a new character draft, replacing any unfinished one."""

    TYPE = "start_creation"


@dataclass(frozen=True)
class GetCreation(Request):
    TYPE = "get_creation"


@dataclass(frozen=True)
class CancelCreation(Request):
    TYPE = "cancel_creation"


@dataclass(frozen=True)
class RollAbilities(Request):
    TYPE = "roll_abilities"


@dataclass(frozen=True)
class ChooseRace(Request):
    TYPE = "choose_race"
    race: str


@dataclass(frozen=True)
class ChooseAlignment(Request):
    TYPE = "choose_alignment"
    alignment: str


@dataclass(frozen=True)
class ChooseGender(Request):
    TYPE = "choose_gender"
    gender: str


@dataclass(frozen=True)
class SetClass(Request):
    TYPE = "set_class"
    pc_class: str
    selected: bool


@dataclass(frozen=True)
class ConfirmChoices(Request):
    """Move on to adjusting ability scores."""

    TYPE = "confirm_choices"


@dataclass(frozen=True)
class AdjustAbility(Request):
    TYPE = "adjust_ability"
    ability: str
    direction: Literal["up", "down"]


@dataclass(frozen=True)
class ResetAdjustments(Request):
    TYPE = "reset_adjustments"


@dataclass(frozen=True)
class ConfirmAdjustments(Request):
    TYPE = "confirm_adjustments"


@dataclass(frozen=True)
class RollHitPoints(Request):
    TYPE = "roll_hit_points"


@dataclass(frozen=True)
class ChooseModel(Request):
    TYPE = "choose_model"
    model: str


@dataclass(frozen=True)
class FinishCreation(Request):
    """Add the finished character to the roster."""

    TYPE = "finish_creation"
    name: str


@dataclass(frozen=True)
class GetCombatView(Request):
    """Ask for the combat test view's layout, placement, and turn order."""

    TYPE = "get_combat_view"


@dataclass(frozen=True)
class CompleteCombatTurn(Request):
    """Finish the active combatant's turn."""

    TYPE = "complete_combat_turn"


@dataclass(frozen=True)
class EndCombat(Request):
    """Leave the current combat encounter."""

    TYPE = "end_combat"


@dataclass(frozen=True)
class PrepareTestPage(Request):
    """Fill the session with sample data for a test page."""

    TYPE = "prepare_test_page"
    page: str


@dataclass(frozen=True)
class RestoreTestSandbox(Request):
    """Restore the game that a test-page session replaced."""

    TYPE = "restore_test_sandbox"


def encode_request(message: Request) -> str:
    return codec.dumps({"type": message.TYPE, "body": codec.to_data(message)})


def decode_request(text: str) -> Request:
    data = codec.loads(text)
    if type(data) is not dict or set(data) != {"type", "body"}:
        raise ProtocolError("request must have exactly 'type' and 'body'")
    kind = data["type"]
    if type(kind) is not str or kind not in REQUEST_TYPES:
        raise ProtocolError("unknown request type")
    return codec.from_data(REQUEST_TYPES[kind], data["body"], kind)
