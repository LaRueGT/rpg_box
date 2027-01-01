"""What the server tells a client.

These views hold only what the player is allowed to know. Hidden discoveries,
unrevealed encounters, choice effects, and concealed targets stay on the server.
"""

from dataclasses import dataclass
from enum import StrEnum

from protocol import codec


DIRECTION_OFFSETS = {
    "north": (0, 1),
    "east": (1, 0),
    "south": (0, -1),
    "west": (-1, 0),
}


class Phase(StrEnum):
    """The part of the adventure the party is in, which limits valid requests."""

    SCENE = "scene"
    EXPLORATION = "exploration"
    CAMP = "camp"
    ENCOUNTER = "encounter"
    DRAMA_ROLL = "drama_roll"
    DISTRIBUTION = "distribution"


@dataclass(frozen=True)
class ChoiceView:
    label: str
    value: str


@dataclass(frozen=True)
class ScenePage:
    text: str
    art: str | None = None


@dataclass(frozen=True)
class SceneView:
    pages: tuple[ScenePage, ...]
    choices: tuple[ChoiceView, ...] = ()
    show_choices_immediately: bool = False


@dataclass(frozen=True)
class MemberView:
    id: str
    name: str
    current_hp: int | float
    max_hp: int | float
    armor_class: int | None
    model: str = "fighter"


@dataclass(frozen=True)
class AbilityView:
    name: str
    score: int | float
    modifier: int | None


@dataclass(frozen=True)
class EquipmentView:
    slot: str
    item_name: str | None


@dataclass(frozen=True)
class CharacterSheetView:
    """A full character sheet with derived values computed by the server."""

    member: MemberView
    race: str | None
    alignment: str | None
    classes: tuple[str, ...]
    levels: tuple[int, ...]
    thaco: int
    melee_bonus: int | None
    missile_bonus: int | None
    abilities: tuple[AbilityView, ...]
    saving_throws: dict[str, int | None]
    equipment: tuple[EquipmentView, ...]
    encumbrance: int | float
    carrying_capacity: int | float
    movement_rate: int


@dataclass(frozen=True)
class DramaRollSpecView:
    die: str
    reveal_target: bool
    target: float | None = None
    comparison: str | None = None


@dataclass(frozen=True)
class DramaRollResultView:
    die: str
    value: int
    success: bool
    roll_text: str


@dataclass(frozen=True)
class EncounterView:
    id: str
    name: str
    text: str
    drama_roll: DramaRollSpecView | None = None
    drama_result: DramaRollResultView | None = None
    subtype: str = "generic"


@dataclass(frozen=True)
class CampView:
    safe: bool


class InventoryMode(StrEnum):
    MANAGE = "manage"
    TEST_SHOP = "test_shop"
    TREASURE = "treasure"
    SHOP = "shop"


@dataclass(frozen=True)
class ItemView:
    """An item as the player sees it; values stay hidden until appraised."""

    id: str
    name: str
    location: str = ""  # Equipment slot, container name, or carrying place.
    price: int | float | None = None  # Set only for shop stock.


@dataclass(frozen=True)
class CarrierView:
    id: str
    name: str
    items: tuple[ItemView, ...]
    encumbrance: int | float
    carrying_capacity: int | float
    movement_rate: int
    gold: int | float


@dataclass(frozen=True)
class InventoryView:
    mode: InventoryMode = InventoryMode.MANAGE
    characters: tuple[CarrierView, ...] = ()
    available: tuple[ItemView, ...] = ()
    pooled_gold: int | float | None = None  # None when pooling is unavailable.
    can_appraise: bool = False


@dataclass(frozen=True)
class AdventureState:
    """Everything the client may know about the adventure right now."""

    revision: int
    phase: Phase
    area_id: str
    map_id: str | None
    position: tuple[int, int]
    facing: str
    time_display: str
    party: tuple[MemberView, ...]
    scene: SceneView
    search_targets: tuple[ChoiceView, ...] = ()
    encounter: EncounterView | None = None
    camp: CampView | None = None
    inventory: InventoryView = InventoryView()
    roster: tuple[MemberView, ...] = ()
    max_party_size: int = 0


@dataclass(frozen=True)
class MapObjectView:
    id: str
    model: str
    x: int = 1
    y: int = 1


@dataclass(frozen=True)
class MapCellView:
    id: int
    x: int
    y: int
    boundaries: dict[str, str]  # direction -> "wall", "open", or "doorway"
    objects: tuple[MapObjectView, ...] = ()


@dataclass(frozen=True)
class SignpostView:
    id: str
    label: str
    position: tuple[int, int]
    offset: tuple[float, float]
    heading: float


@dataclass(frozen=True)
class MapView:
    """The visible geometry of an area."""

    id: str
    cell_size_feet: int
    cells: tuple[MapCellView, ...]
    signposts: tuple[SignpostView, ...] = ()


class CreationStage(StrEnum):
    CHOOSE = "choose"
    ADJUST = "adjust"
    ROLL_HP = "roll_hp"
    NAME = "name"


@dataclass(frozen=True)
class CreationAbility:
    name: str
    rolled: int | None = None
    score: int | None = None
    modifier: int | None = None
    can_raise: bool = False
    can_lower: bool = False


@dataclass(frozen=True)
class CreationOption:
    value: str
    label: str
    enabled: bool = False
    selected: bool = False
    exp_factor: float | None = None  # Set for classes once they can be chosen.


@dataclass(frozen=True)
class CreationView:
    """One player's unfinished character and the choices open to it."""

    stage: CreationStage
    rolled: bool
    abilities: tuple[CreationAbility, ...]
    races: tuple[CreationOption, ...]
    alignments: tuple[CreationOption, ...]
    genders: tuple[CreationOption, ...]
    classes: tuple[CreationOption, ...]
    models: tuple[CreationOption, ...]
    can_continue: bool
    points: int = 0
    attack_values: tuple[tuple[int, int], ...] = ()  # (target AC, roll needed)
    max_hp: int | None = None


@dataclass(frozen=True)
class CombatantView:
    """One character or NPC as the combat screen may show them."""

    id: str
    name: str
    side: str
    square: tuple[int, int]
    model: str
    initiative_rolls: tuple[int, ...] = ()
    current_hp: int | float | None = None
    max_hp: int | float | None = None
    armor_class: int | None = None


@dataclass(frozen=True)
class CombatView:
    """Placement and turn order for the combat test view.

    Squares are zero-based combat tiles, three per 10-foot map cell on each axis.
    """

    area_id: str
    position: tuple[int, int]
    party: tuple[MemberView, ...]
    party_squares: tuple[tuple[int, int], ...]
    opponent_square: tuple[int, int] | None
    map: MapView | None = None
    combatants: tuple[CombatantView, ...] = ()
    turn_order: tuple[str, ...] = ()
    active_combatant_id: str | None = None
    round_number: int = 0
    round_seconds: int = 10
    log: tuple[str, ...] = ()


@dataclass(frozen=True)
class Outcome:
    """Details of one accepted request that the new state does not show."""

    moved: bool = False
    exit_available: bool = False
    encounter_started: str | None = None
    rest_seconds: int = 0
    healed: int | float = 0
    appraised_value: int | float | None = None
    created_character_id: str | None = None


@dataclass(frozen=True)
class Response:
    """The reply to one request, always carrying the current state."""

    accepted: bool
    state: AdventureState
    outcome: Outcome = Outcome()
    error: str = ""
    world_map: MapView | None = None
    sheets: tuple[CharacterSheetView, ...] = ()
    creation: CreationView | None = None
    combat: CombatView | None = None


def encode_response(response: Response) -> str:
    return codec.dumps(codec.to_data(response))


def decode_response(text: str) -> Response:
    return codec.from_data(Response, codec.loads(text), "response")


def encode_update(state: AdventureState) -> str:
    return codec.dumps(codec.to_data(state))


def decode_update(text: str) -> AdventureState:
    return codec.from_data(AdventureState, codec.loads(text), "update")
