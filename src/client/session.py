"""Sign in to a server and hold the resulting client."""

from collections.abc import Callable
from enum import StrEnum
import logging

from client.game_client import GameClient
from protocol.auth import Connector, Credentials, Hello, decode_welcome, encode_hello
from protocol.codec import ProtocolError


logger = logging.getLogger(__name__)


class SessionStatus(StrEnum):
    SIGNED_OUT = "signed_out"
    CONNECTING = "connecting"
    SIGNED_IN = "signed_in"
    FAILED = "failed"


class ClientSession:
    """Track whether this player is connected.

    `credentials` supplies what to present at sign-in. A future login screen
    would provide its own callable here.
    """

    def __init__(
        self,
        connector: Connector,
        credentials: Callable[[], Credentials] = Credentials,
    ):
        self._connector = connector
        self._credentials = credentials
        self.status = SessionStatus.SIGNED_OUT
        self.client: GameClient | None = None
        self.error = ""

    def sign_in(self) -> GameClient | None:
        """Connect and authenticate, reusing an open connection.

        Return the client, or None with `error` set when sign-in fails.
        """
        if self.client is not None:
            return self.client
        self.status, self.error = SessionStatus.CONNECTING, ""
        connection = None
        try:
            text, connection = self._connector.open(
                encode_hello(Hello(credentials=self._credentials()))
            )
            welcome = decode_welcome(text)
            if not welcome.accepted or connection is None:
                return self._fail(welcome.error or "Sign-in was refused.", connection)
            self.client = GameClient(connection, welcome.account_name)
        except (ConnectionError, ProtocolError):
            logger.exception("Could not sign in")
            return self._fail("Could not connect to the server.", connection)
        self.status = SessionStatus.SIGNED_IN
        return self.client

    def sign_out(self) -> None:
        if self.client is not None:
            self.client.close()
        self.client = None
        self.status, self.error = SessionStatus.SIGNED_OUT, ""

    def _fail(self, error: str, connection) -> None:
        if connection is not None:
            connection.close()
        self.status, self.error = SessionStatus.FAILED, error
        return None
