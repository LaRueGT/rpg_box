"""Decide who may connect to the server.

Replace `LocalAuthenticator` with a real check before exposing a server to
other machines.
"""

from dataclasses import dataclass
from typing import Protocol

from protocol.auth import LOCAL_METHOD, Credentials


@dataclass(frozen=True)
class Account:
    """An authenticated identity."""

    id: str
    name: str


LOCAL_ACCOUNT = Account("local", "Local player")


class AuthenticationError(Exception):
    """Credentials were refused; the message is safe to show the client."""


class Authenticator(Protocol):
    def authenticate(self, credentials: Credentials) -> Account:
        """Return the account for these credentials or raise `AuthenticationError`."""
        ...


class LocalAuthenticator:
    """Admit the single local player without asking for anything."""

    def authenticate(self, credentials: Credentials) -> Account:
        if credentials.method != LOCAL_METHOD:
            raise AuthenticationError("Unsupported sign-in method.")
        return LOCAL_ACCOUNT
