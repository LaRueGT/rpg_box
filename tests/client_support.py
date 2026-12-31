"""Helpers that put a prepared session behind a real server and client."""

from unittest.mock import patch

from adventure_fsm import AdventureFsm
from local_game import LocalGame
from model.character import Character
from model.game_session import GameSession
from model.party import Party
from protocol import requests
from rules import adventure, character_creation, encounter_rules
from server.test_fixtures import make_test_character


def connect(session=None, characters=None, test_pages=True):
    """Return a client signed in to a server that owns `session`."""
    return LocalGame(session, characters, test_pages=test_pages).client_session.sign_in()


def party_of(*members):
    party = Party()
    party.members.extend(members or (Character(),))
    return party


def room_session(party=None, **fields):
    fields.setdefault("position", adventure.FIRST_ROOM_START)
    return GameSession(
        party if party is not None else Party(),
        area_id=adventure.FIRST_ROOM_ID,
        **fields,
    )


def enter_first_room(session):
    """Walk through the authored entrance door into the first room."""
    encounter_rules.enter_encounter(session, adventure.ENTRANCE_DOOR_ENCOUNTER_ID)
    if not encounter_rules.resolve_encounter(session, adventure.ENTER_ROOM_CHOICE):
        raise AssertionError("the entrance door did not admit the party")
    return session


class FsmStub(AdventureFsm):
    """Run adventure handlers without a window, recording requested screens."""

    def __init__(self, session, requests=None, **attributes):
        self.game_session = session
        self.adventure_party = session.party
        self.client = connect(session)
        self.requests = [] if requests is None else requests
        self._shown_encounter_id = session.active_encounter_id
        self.matte_menu_page = None
        self.base_window = None
        self.ui = None
        self.__dict__.update(attributes)

    def request(self, state):
        self.requests.append(state)

    def accept(self, event, handler):
        pass

    def handle_party_done(self):
        pass


def complete_first_page(page):
    """Roll and make choices that every roll allows."""
    page.handle_roll_button()
    page.handle_choice(requests.ChooseRace, "Human")
    page.handle_choice(requests.ChooseAlignment, "Lawful")
    page.handle_choice(requests.ChooseGender, "Female")
    page.handle_class_button(True, "Fighter")


def creation_client(score=12):
    """Return a client whose draft is ready for the second creation page."""
    client = connect()
    client.send(requests.StartCreation())
    scores = dict.fromkeys(character_creation.ABILITY_NAMES, score)
    with patch.object(character_creation, "roll_base_stats", return_value=scores):
        client.send(requests.RollAbilities())
    for request in (
        requests.ChooseRace("Human"),
        requests.ChooseAlignment("Lawful"),
        requests.ChooseGender("Female"),
        requests.SetClass("Fighter", True),
        requests.ConfirmChoices(),
    ):
        assert client.send(request).accepted, request
    return client
