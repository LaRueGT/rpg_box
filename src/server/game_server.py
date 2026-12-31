"""The authoritative owner of one game's state."""

from collections.abc import Callable
from itertools import count
import logging

from model.game_session import GameSession
from model.party import Party
from protocol.auth import PROTOCOL_VERSION, Welcome, decode_hello, encode_welcome
from protocol.codec import ProtocolError
from protocol.requests import Request, decode_request
from protocol.views import AdventureState, Response, encode_response, encode_update
from rules import adventure_flow, inventory_rules
from server import views
from server import creation_handlers, inventory_handlers  # noqa: F401
from server.test_fixtures import TestSandbox
from server.auth import (
    LOCAL_ACCOUNT,
    Account,
    AuthenticationError,
    Authenticator,
    LocalAuthenticator,
)
from server.handlers import HANDLERS, Rejected, Reply
from server.roster_handlers import DraftSlot, GameAccess


logger = logging.getLogger(__name__)


class LocalConnection:
    """An in-process connection bound to one player."""

    def __init__(self, server: "GameServer", player_id: str, account: Account):
        self._server = server
        self.player_id = player_id
        self.account = account
        self.slot = DraftSlot()
        self.listener: Callable[[str], None] | None = None

    def send(self, request: str) -> str:
        return encode_response(self._server.receive(self.player_id, request))

    def on_update(self, listener: Callable[[str], None]) -> None:
        self.listener = listener

    def close(self) -> None:
        self._server.disconnect(self.player_id)


class GameServer:
    """Own the roster and session, and apply validated requests to them.

    All connected players currently share one party.
    """

    def __init__(
        self,
        session: GameSession | None = None,
        characters=None,
        *,
        test_shop: bool = False,
        test_pages: bool = False,
        authenticator: Authenticator | None = None,
    ):
        """`test_shop` offers unlimited free items outside treasure and shops.

        `test_pages` lets a client fill a disposable sandbox for the test-page
        screens. A network server should leave both flags off.
        """
        self._authenticator = authenticator or LocalAuthenticator()
        self.session = session if session is not None else GameSession(Party())
        self.characters = characters if characters is not None else []
        self.test_shop = test_shop
        self._sandbox = TestSandbox(self) if test_pages else None
        self._ids = views.ObjectIds()
        self._revision = 0
        self._player_numbers = count(1)
        self._connections: dict[str, LocalConnection] = {}

    def open(self, hello: str) -> tuple[str, LocalConnection | None]:
        """Check a client's handshake and open a connection if it is admitted."""
        try:
            greeting = decode_hello(hello)
        except ProtocolError:
            return encode_welcome(
                Welcome(False, error="Invalid sign-in request.")
            ), None
        if greeting.protocol_version != PROTOCOL_VERSION:
            error = "This client and server use different versions."
            return encode_welcome(Welcome(False, error=error)), None
        try:
            account = self._authenticator.authenticate(greeting.credentials)
        except AuthenticationError as refusal:
            return encode_welcome(Welcome(False, error=str(refusal))), None
        connection = self.connect(account)
        welcome = Welcome(True, connection.player_id, account.name)
        return encode_welcome(welcome), connection

    def connect(self, account: Account = LOCAL_ACCOUNT) -> LocalConnection:
        """Open a connection for an already trusted account.

        Clients coming from outside this process must go through `open`.
        """
        player_id = f"player-{next(self._player_numbers)}"
        connection = LocalConnection(self, player_id, account)
        self._connections[player_id] = connection
        return connection

    def account_for(self, player_id: str) -> Account:
        self._require_player(player_id)
        return self._connections[player_id].account

    def disconnect(self, player_id: str) -> None:
        self._connections.pop(player_id, None)

    def _inventory(self) -> inventory_rules.InventoryContext:
        return inventory_rules.context_for(
            self.session, self.characters, self.test_shop
        )

    def state(self) -> AdventureState:
        return views.adventure_state(
            self.session,
            self._ids,
            self._revision,
            views.inventory_view(self._inventory(), self._ids),
            self.characters,
        )

    def receive(self, player_id: str, text: str) -> Response:
        """Decode and handle an encoded request from a connected player."""
        self._require_player(player_id)
        try:
            request = decode_request(text)
        except ProtocolError as error:
            return self._reject(f"Invalid request: {error}")
        return self.handle(player_id, request)

    def handle(self, player_id: str, request: Request) -> Response:
        self._require_player(player_id)
        handler = HANDLERS.get(type(request))
        if handler is None:
            return self._reject("Unknown request.")
        phase = adventure_flow.current_phase(self.session)
        if handler.phases is not None and phase not in handler.phases:
            return self._reject(f"That is not possible during {phase.value}.")
        try:
            target = (
                GameAccess(
                    self.session,
                    self.characters,
                    self._ids,
                    self._inventory(),
                    self._connections[player_id].slot,
                    self._sandbox,
                )
                if handler.uses_game
                else self.session
            )
            result = handler.apply(target, request)
        except Rejected as rejection:
            return self._reject(str(rejection))
        except (ValueError, NotImplementedError):
            logger.exception("Rules could not apply %r", request)
            return self._reject("That action could not be completed.")

        if not handler.read_only:
            self._revision += 1
        state = self.state()
        if not handler.read_only:
            self._notify_others(player_id, state)
        if isinstance(result, Reply):
            return Response(
                True,
                state,
                result.outcome,
                world_map=result.world_map,
                sheets=result.sheets,
                creation=result.creation,
                combat=result.combat,
            )
        return Response(True, state, result)

    def _require_player(self, player_id: str) -> None:
        if player_id not in self._connections:
            raise PermissionError(f"{player_id!r} is not connected")

    def _reject(self, error: str) -> Response:
        return Response(False, self.state(), error=error)

    def _notify_others(self, player_id: str, state: AdventureState) -> None:
        for other_id, connection in list(self._connections.items()):
            if other_id != player_id and connection.listener is not None:
                connection.listener(encode_update(state))
