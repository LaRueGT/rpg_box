"""Host an in-process server that the client signs in to.

This is the only module that imports both sides. The session and roster
properties are for trusted host and test setup; screens talk to the client.
"""

from client import ClientSession
from server import GameServer


class LocalGame:
    def __init__(self, session=None, characters=None, test_pages=True):
        self._server = GameServer(
            session, characters, test_shop=True, test_pages=test_pages
        )
        self.client_session = ClientSession(self._server)

    @property
    def session(self):
        return self._server.session

    @session.setter
    def session(self, session):
        self._server.session = session

    @property
    def characters(self):
        return self._server.characters

    @characters.setter
    def characters(self, characters):
        self._server.characters = characters
