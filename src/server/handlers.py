"""Validate each request against the game state and apply it through rules.

Every request type in `protocol.requests` needs an entry in `HANDLERS`.
Inventory, roster, and creation handlers live in the `*_handlers.py` modules.
A handler returns an `Outcome` (or a `Reply`) to accept or raises `Rejected`.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from model.game_session import GameSession
from protocol import requests
from protocol.views import (
    CharacterSheetView,
    CombatView,
    CreationView,
    MapView,
    Outcome,
    Phase,
)
from rules import adventure, adventure_flow, combat_rules
from rules.encounters import drama_roll
from server import views


TURN_OFFSETS = {"left": -1, "right": 1, "around": 2}


class Rejected(Exception):
    """The request is not allowed; the message is safe to show the client."""


@dataclass(frozen=True)
class Handler:
    apply: Callable[[Any, requests.Request], Outcome]
    phases: frozenset[Phase] | None = None  # None allows every phase
    read_only: bool = False  # Shared state is untouched; others are not told.
    uses_game: bool = False  # `apply` receives a `GameAccess`, not the session.


@dataclass(frozen=True)
class Reply:
    """Extra response fields returned by a handler."""

    world_map: MapView | None = None
    sheets: tuple[CharacterSheetView, ...] = ()
    creation: CreationView | None = None
    combat: CombatView | None = None
    outcome: Outcome = Outcome()


HANDLERS: dict[type[requests.Request], Handler] = {}


def handles(kind, *phases: Phase, read_only: bool = False, uses_game: bool = False):
    def register(apply):
        HANDLERS[kind] = Handler(apply, frozenset(phases) or None, read_only, uses_game)
        return apply

    return register


def _require(condition, message: str) -> None:
    if not condition:
        raise Rejected(message)


def _require_encounter(session: GameSession, encounter_id: str) -> None:
    _require(
        session.active_encounter_id == encounter_id, "That encounter is not active."
    )


@handles(requests.GetState, read_only=True)
def get_state(session, request):
    return Outcome()


@handles(requests.GetMap, read_only=True)
def get_map(session, request):
    world_map = adventure.map_for_session(session)
    if world_map is None:
        raise Rejected("This area has no map.")
    return Reply(world_map=views.map_view(world_map))


@handles(requests.GetCombatView, uses_game=True)
def get_combat_view(game, request):
    combat = views.combat_view(game.session, game.ids)
    _require(combat is not None, "This area has no combat map.")
    return Reply(combat=combat)


@handles(requests.CompleteCombatTurn, uses_game=True)
def complete_combat_turn(game, request):
    _require(game.session.combat is not None, "Combat is not active.")
    combat_rules.complete_turn(game.session)
    combat = views.combat_view(game.session, game.ids)
    _require(combat is not None, "This area has no combat map.")
    return Reply(combat=combat)


@handles(requests.EndCombat)
def end_combat(session, request):
    combat_rules.end_combat(session)
    return Outcome()


@handles(requests.BeginAdventure)
def begin_adventure(session, request):
    _require(adventure_flow.begin(session), "Assign at least one party member first.")
    return Outcome()


@handles(requests.ChooseSceneOption, Phase.SCENE)
def choose_scene_option(session, request):
    offered = views.scene_view(adventure.scene_for_session(session)).choices
    _require(
        any(choice.value == request.choice for choice in offered)
        and adventure.apply_choice(session, request.choice).accepted,
        "That choice is not available.",
    )
    return Outcome()


@handles(requests.MoveForward, Phase.EXPLORATION)
def move_forward(session, request):
    movement = adventure.move_forward(session)
    _require(
        movement.moved
        or movement.encounter_id is not None
        or movement.exit_area_id is not None,
        "The way is blocked.",
    )
    return Outcome(
        moved=movement.moved,
        exit_available=movement.exit_area_id is not None
        and movement.encounter_id is None,
        encounter_started=movement.encounter_id,
    )


@handles(requests.Turn, Phase.EXPLORATION)
def turn(session, request):
    _require(
        adventure.turn(session, TURN_OFFSETS[request.direction]), "You cannot turn now."
    )
    return Outcome()


@handles(requests.Search, Phase.EXPLORATION)
def search(session, request):
    result = adventure.search(session, request.target)
    _require(result.accepted, "You cannot search that here.")
    return Outcome(encounter_started=result.encounter_id)


@handles(requests.LeaveArea, Phase.EXPLORATION)
def leave_area(session, request):
    _require(
        adventure.exit_ahead(session) is not None
        and adventure.apply_choice(session, adventure.EXIT_ROOM_CHOICE).accepted,
        "There is no exit ahead.",
    )
    return Outcome()


@handles(requests.ChooseEncounterOption, Phase.ENCOUNTER)
def choose_encounter_option(session, request):
    _require_encounter(session, request.encounter_id)
    _require(
        adventure_flow.choose_encounter_option(session, request.choice),
        "That choice is not available.",
    )
    return Outcome()


@handles(requests.RollDrama, Phase.DRAMA_ROLL)
def roll_drama(session, request):
    _require_encounter(session, request.encounter_id)
    drama_roll.roll_drama_encounter(session, request.encounter_id)
    return Outcome()


@handles(requests.CompleteDrama, Phase.DRAMA_ROLL)
def complete_drama(session, request):
    _require_encounter(session, request.encounter_id)
    _require(
        drama_roll.complete_drama_encounter(session, request.encounter_id),
        "Roll before continuing.",
    )
    return Outcome()


@handles(requests.MakeCamp, Phase.EXPLORATION)
def make_camp(session, request):
    _require(adventure_flow.make_camp(session), "You cannot camp here.")
    return Outcome()


@handles(requests.Rest, Phase.CAMP)
def rest(session, request):
    result = adventure_flow.rest(session)
    _require(result.rested or result.encounter_id is not None, "You cannot rest now.")
    return Outcome(
        encounter_started=result.encounter_id,
        rest_seconds=result.seconds,
        healed=result.healed,
    )


@handles(requests.BreakCamp, Phase.CAMP)
def break_camp(session, request):
    adventure_flow.break_camp(session)
    return Outcome()


@handles(requests.FinishDistribution, Phase.DISTRIBUTION)
def finish_distribution(session, request):
    adventure_flow.finish_distribution(session)
    return Outcome()


TEST_PAGES = frozenset(
    (
        "Intro",
        "Cover",
        "Demo",
        "Main",
        "Chargen",
        "ChargenP2",
        "CharacterSheet",
        "Party",
        "DeleteCharacter",
        "ItemManagement",
        "MatteMenu",
        "Exploration",
        "Combat",
    )
)


@handles(requests.PrepareTestPage, uses_game=True)
def prepare_test_page(game, request):
    _require(game.sandbox is not None, "Test pages are not available.")
    _require(request.page in TEST_PAGES, "That test page is not available.")
    game.sandbox.prepare(request.page, game.slot)
    return Outcome()


@handles(requests.RestoreTestSandbox, uses_game=True)
def restore_test_sandbox(game, request):
    _require(game.sandbox is not None, "Test pages are not available.")
    game.sandbox.restore()
    return Outcome()
