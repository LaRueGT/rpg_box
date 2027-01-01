"""The request/response boundary between the client and the game server."""

from dataclasses import replace
import json

import pytest

from client import GameClient
from client_support import FsmStub, connect, party_of, room_session
from local_game import LocalGame
from model.encounter import Choice, Combat, DramaRollSpec
from model.game_session import GameSession
from model.party import Party
from model.world_map import DIRECTION_OFFSETS, SearchDiscovery
from protocol import requests, views
from protocol.codec import MAX_MESSAGE_LENGTH, MAX_STRING_LENGTH, ProtocolError
from protocol.views import Phase
from rules import adventure, encounter_data, encounter_rules
from server import GameServer
from server.handlers import HANDLERS


def _server(session):
    server = GameServer(session)
    return server, server.connect()


def _raw(connection, kind, **body):
    return views.decode_response(
        connection.send(json.dumps({"type": kind, "body": body}))
    )


def test_every_request_has_a_handler_and_round_trips():
    assert set(HANDLERS) == set(requests.REQUEST_TYPES.values())
    samples = [
        requests.MoveForward(),
        requests.Turn("left"),
        requests.Search("floor"),
        requests.ChooseEncounterOption("test_guard", "resolve"),
    ]
    for sample in samples:
        assert requests.decode_request(requests.encode_request(sample)) == sample
    assert views.DIRECTION_OFFSETS == DIRECTION_OFFSETS


def test_move_returns_authoritative_position_and_scene():
    session = room_session(party_of())
    client = connect(session)
    response = client.send(requests.MoveForward())
    assert response.accepted and response.outcome.moved
    assert response.state.position == session.position == (2, 2)
    assert client.state is response.state
    assert "hallway" in response.state.scene.pages[0].text
    assert [target.value for target in response.state.search_targets] == ["floor"]

    assert client.send(requests.Turn("left")).state.facing == "west"
    blocked = client.send(requests.MoveForward())
    assert not blocked.accepted and blocked.error
    assert blocked.state.position == (2, 2)
    assert blocked.state.revision == client.state.revision == 2


def _reject_malformed(text):
    session = room_session()
    _, connection = _server(session)
    response = views.decode_response(connection.send(text))
    assert not response.accepted
    assert response.error.startswith("Invalid request")
    assert (session.position, session.facing, session.elapsed_seconds) == (
        (2, 1),
        "north",
        0,
    )


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("not json", id="not-json"),
        pytest.param("[]", id="json-array"),
        pytest.param(json.dumps({"type": "teleport", "body": {}}), id="unknown-type"),
        pytest.param(
            json.dumps({"type": ["move_forward"], "body": {}}), id="non-string-type"
        ),
        pytest.param(
            json.dumps({"type": "move_forward", "body": {"position": [2, 9]}}),
            id="unexpected-body-field",
        ),
        pytest.param(
            json.dumps({"type": "move_forward", "body": {}, "player_id": "player-2"}),
            id="unexpected-request-field",
        ),
        pytest.param(
            json.dumps({"type": "turn", "body": {"direction": "up"}}),
            id="invalid-direction",
        ),
        pytest.param(json.dumps({"type": "turn", "body": {}}), id="missing-body-field"),
        pytest.param(
            json.dumps({"type": "search", "body": {"target": 5}}), id="wrong-field-type"
        ),
    ],
)
def test_malformed_requests_are_rejected(text):
    _reject_malformed(text)


@pytest.mark.parametrize(
    "kind",
    [
        "deeply-nested-json",
        "oversized-string",
        "oversized-message",
    ],
)
def test_oversized_or_deeply_nested_requests_are_rejected(kind):
    payloads = {
        "deeply-nested-json": "[" * 20_000,
        "oversized-string": json.dumps(
            {"type": "search", "body": {"target": "x" * (MAX_STRING_LENGTH + 1)}}
        ),
        "oversized-message": "x" * (MAX_MESSAGE_LENGTH + 1),
    }
    _reject_malformed(payloads[kind])


def test_responses_reject_live_objects():
    state = connect(room_session()).state
    with pytest.raises(ProtocolError):
        views.encode_response(views.Response(True, replace(state, party=(object(),))))


@pytest.mark.parametrize(
    ("fields", "request_"),
    [
        ({}, requests.Rest()),
        ({}, requests.BreakCamp()),
        ({}, requests.FinishDistribution()),
        ({}, requests.LeaveArea()),
        ({}, requests.ChooseSceneOption("enter_room")),
        ({}, requests.Search("treasure-chest")),
        ({}, requests.RollDrama("test_d4")),
        ({"camping": True}, requests.MoveForward()),
        ({"camping": True}, requests.MakeCamp()),
        ({"pending_treasure": []}, requests.MoveForward()),
        ({"active_encounter_id": "test_guard"}, requests.MoveForward()),
        ({"active_encounter_id": "test_guard"}, requests.MakeCamp()),
        (
            {"active_encounter_id": "test_guard"},
            requests.ChooseEncounterOption("room_exit", "exit_room"),
        ),
        (
            {"active_encounter_id": "test_guard"},
            requests.ChooseEncounterOption("test_guard", "exit_room"),
        ),
        ({"active_encounter_id": "test_d4"}, requests.CompleteDrama("test_d4")),
        ({"active_encounter_id": "test_d4"}, requests.RollDrama("test_d6")),
    ],
)
def test_requests_outside_the_current_phase_are_rejected(fields, request_):
    session = room_session(party_of(), **fields)
    before = dict(vars(session))
    response = connect(session).send(request_)
    assert not response.accepted and response.error
    assert vars(session) == before


def test_begin_requires_a_party_and_maps_exist_only_indoors():
    client = connect(GameSession(Party()))
    assert not client.send(requests.BeginAdventure()).accepted
    assert client.world_map() is None
    assert not client.send(requests.GetMap()).accepted
    assert not client.send(requests.GetCombatView()).accepted


def test_combat_view_places_the_party_and_a_test_opponent():
    from rules.combat_spawning import (
        MAX_ENEMY_DISTANCE,
        MIN_ENEMY_DISTANCE,
        nearest_tactical_distance,
        tactical_squares,
    )

    session = room_session(party_of())
    client = connect(session, list(session.party.members))
    combat = client.combat_view()

    assert combat is not None and combat.map is not None
    assert combat.position == adventure.FIRST_ROOM_START
    assert len(combat.party) == 1
    assert combat.party[0].model == "fighter"
    assert set(combat.party_squares) <= tactical_squares(adventure.FIRST_ROOM_MAP)
    assert combat.opponent_square in tactical_squares(adventure.FIRST_ROOM_MAP)
    assert combat.opponent_square not in combat.party_squares
    assert MIN_ENEMY_DISTANCE <= nearest_tactical_distance(
        adventure.FIRST_ROOM_MAP, combat.party_squares, combat.opponent_square
    ) <= MAX_ENEMY_DISTANCE
    assert combat.round_number == 1
    assert combat.active_combatant_id in combat.turn_order
    assert len(combat.combatants) == 2


def test_empty_party_still_receives_a_placeholder_combat_square():
    session = room_session(Party())
    combat = connect(session).combat_view()
    assert combat.party == ()
    assert len(combat.party_squares) == 1
    assert combat.opponent_square is not None


def test_test_pages_are_refused_when_the_server_disables_them():
    server = GameServer(GameSession(Party()))
    client = GameClient(server.connect())
    assert not client.send(requests.PrepareTestPage("Main")).accepted
    assert not client.send(requests.RestoreTestSandbox()).accepted


def test_test_sandbox_fills_and_restores_the_original_game():
    game = LocalGame(GameSession(Party()), [])
    client = game.client_session.sign_in()
    original_characters = game.characters
    original_session = game.session

    assert client.send(requests.PrepareTestPage("Exploration")).accepted
    assert len(game.session.party.members) == 4
    assert game.session.area_id == adventure.FIRST_ROOM_ID
    assert game.characters is not original_characters

    assert client.send(requests.RestoreTestSandbox()).accepted
    assert game.characters is original_characters
    assert game.session is original_session
    assert game.characters == []
    assert game.session.party.members == []


def test_unsupported_effects_are_rejected_without_crashing(monkeypatch):
    fight = replace(
        encounter_data.ENCOUNTERS["test_guard"],
        id="fight",
        choices=(Choice("Fight", "fight", (Combat("goblins"),)),),
    )
    monkeypatch.setitem(encounter_data.ENCOUNTERS, "fight", fight)
    session = room_session(active_encounter_id="fight")
    response = connect(session).send(requests.ChooseEncounterOption("fight", "fight"))
    assert not response.accepted
    assert session.active_encounter_id == "fight"


def test_camp_and_distribution_flow():
    session = room_session(party_of(), position=(1, 10))
    session.party.members[0].max_hp = 8
    session.party.members[0].damage_taken = 3
    client = connect(session)
    state = client.send(requests.MakeCamp()).state
    assert state.phase is Phase.CAMP and state.camp.safe
    rested = client.send(requests.Rest())
    assert rested.outcome.healed == 3 and rested.state.party[0].current_hp == 8
    assert client.send(requests.BreakCamp()).state.phase is Phase.EXPLORATION

    session.position = (3, 6)
    found = client.send(requests.Search("treasure-chest"))
    assert found.outcome.encounter_started == "first_room_treasure"
    assert found.state.phase is Phase.ENCOUNTER
    choice = found.state.scene.choices[0].value
    opened = client.send(requests.ChooseEncounterOption("first_room_treasure", choice))
    assert opened.state.phase is Phase.DISTRIBUTION
    assert client.send(requests.FinishDistribution()).state.phase is Phase.EXPLORATION


def test_hidden_content_stays_on_the_server(monkeypatch):
    world_map = adventure.FIRST_ROOM_MAP
    secret = SearchDiscovery("secret_floor_cache")
    cells = tuple(
        replace(cell, encounter_id="secret_ambush", floor_search=secret)
        if cell.position == (2, 2)
        else cell
        for cell in world_map.cells
    )
    monkeypatch.setattr(adventure, "FIRST_ROOM_MAP", replace(world_map, cells=cells))
    session = room_session(event_flags={"secret_flag": True})
    _, connection = _server(session)
    for kind in ("get_map", "get_state"):
        text = connection.send(json.dumps({"type": kind, "body": {}}))
        assert "secret" not in text
    assert _raw(connection, "get_map").world_map.signposts


def test_concealed_drama_target_is_withheld(monkeypatch):
    hidden = replace(
        encounter_data.ENCOUNTERS["test_d20"],
        id="hidden",
        drama_roll=DramaRollSpec("d20", 13.5, "at_least", False),
    )
    monkeypatch.setitem(encounter_data.ENCOUNTERS, "hidden", hidden)
    session = room_session()
    encounter_rules.enter_encounter(session, "hidden")
    _, connection = _server(session)
    for kind, body in (("get_state", {}), ("roll_drama", {"encounter_id": "hidden"})):
        text = connection.send(json.dumps({"type": kind, "body": body}))
        assert "13.5" not in text and "at_least" not in text
    assert _raw(connection, "get_state").state.encounter.drama_result is not None


def test_character_ids_are_stable_across_reordering():
    party = party_of()
    party.add_member(party_of().members[0])
    client = connect(room_session(party))
    ids = [member.id for member in client.state.party]
    assert len(set(ids)) == 2
    party.members.reverse()
    assert [member.id for member in client.refresh().party] == ids[::-1]


def test_other_players_receive_updates():
    server = GameServer(room_session())
    first, second = GameClient(server.connect()), GameClient(server.connect())
    assert first.player_id != second.player_id
    seen_first, seen_second = [], []
    first.subscribe(seen_first.append)
    unsubscribe = second.subscribe(seen_second.append)

    first.send(requests.MoveForward())
    assert not seen_first
    assert [state.position for state in seen_second] == [(2, 2)]
    assert second.state.position == (2, 2)

    first.send(requests.GetState())
    first.send(requests.Rest())
    assert len(seen_second) == 1
    unsubscribe()
    first.send(requests.Turn("around"))
    assert len(seen_second) == 1 and second.state.facing == "south"

    second.close()
    with pytest.raises(PermissionError):
        second.refresh()
    with pytest.raises(PermissionError):
        server.handle("player-99", requests.GetState())


def test_fsm_follows_another_players_update():
    server = GameServer(room_session(position=(2, 2)))
    fsm = FsmStub(server.session, client=GameClient(server.connect()), state="Combat")
    fsm.client.subscribe(fsm.handle_adventure_update)
    other = GameClient(server.connect())
    other.send(requests.Turn("around"))
    assert fsm.requests == []
    other.send(requests.Turn("around"))
    fsm.state = "Exploration"
    other.send(requests.MoveForward())
    assert fsm.requests == ["Encounter"]


def test_exit_prompt_and_pushed_updates_in_the_running_game(monkeypatch):
    from direct.showbase.MessengerGlobal import messenger
    from direct.showbase.ShowBase import ShowBase
    from panda3d.core import loadPrcFileData

    from local_game import LocalGame
    from master_fsm import MasterFSM

    world_map = adventure.FIRST_ROOM_MAP
    cell = world_map.cell_at(adventure.FIRST_ROOM_START)
    doorway = replace(cell.boundaries["south"], encounter_id=None)
    opened = replace(cell, boundaries={**cell.boundaries, "south": doorway})
    cells = tuple(opened if other is cell else other for other in world_map.cells)
    monkeypatch.setattr(adventure, "FIRST_ROOM_MAP", replace(world_map, cells=cells))

    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    fsm = None
    try:
        game = LocalGame(room_session(party_of()))
        other = GameClient(game._server.connect())
        fsm = MasterFSM(base, game)
        fsm.main_begin_adventuring()
        page = fsm.exploration_page

        other.send(requests.MoveForward())
        assert fsm.exploration_page is page
        assert "POS   2,2" in page.status_label["text"]
        other.send(requests.MakeCamp())
        assert fsm.state == "Camp"
        other.send(requests.Rest())
        assert "TIME  8:00 PM" in fsm.camp_page.status_label["text"]
        other.send(requests.BreakCamp())
        assert fsm.state == "Exploration"

        for key in ("s", "w", "w"):
            messenger.send(key)
        button = fsm.exploration_page.buttons._items[0]
        assert button["text"] == "Exit room"
        button["command"](*button["extraArgs"])
        assert fsm.state == "MatteMenu"
        assert game.session.area_id == adventure.DUNGEON_ENTRANCE_ID
    finally:
        if fsm is not None:
            fsm.request("Off")
        base.destroy()
