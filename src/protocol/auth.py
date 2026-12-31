"""The handshake that opens a connection and identifies the player."""

from dataclasses import dataclass, field
from typing import Protocol

from protocol import codec
from protocol.connection import Connection


PROTOCOL_VERSION = 1
LOCAL_METHOD = "local"


@dataclass(frozen=True)
class Credentials:
    """What a client presents to prove who it is.

    `method` names the scheme, such as "local" now or a token scheme later.
    `secret` is kept out of `repr` so it does not reach logs.
    """

    method: str = LOCAL_METHOD
    account: str = ""
    secret: str = field(default="", repr=False)


@dataclass(frozen=True)
class Hello:
    """The first message a client sends."""

    protocol_version: int = PROTOCOL_VERSION
    credentials: Credentials = Credentials()


@dataclass(frozen=True)
class Welcome:
    """The server's answer to `Hello`."""

    accepted: bool
    player_id: str = ""
    account_name: str = ""
    error: str = ""


class Connector(Protocol):
    """Reach a server and perform the handshake."""

    def open(self, hello: str) -> tuple[str, Connection | None]:
        """Return the encoded `Welcome` and, if accepted, a connection.

        Raise `ConnectionError` when the server cannot be reached.
        """
        ...


def encode_hello(hello: Hello) -> str:
    return codec.dumps(codec.to_data(hello))


def decode_hello(text: str) -> Hello:
    return codec.from_data(Hello, codec.loads(text), "hello")


def encode_welcome(welcome: Welcome) -> str:
    return codec.dumps(codec.to_data(welcome))


def decode_welcome(text: str) -> Welcome:
    return codec.from_data(Welcome, codec.loads(text), "welcome")
