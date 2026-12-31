"""The link between one client and the server."""

from collections.abc import Callable
from typing import Protocol


class Connection(Protocol):
    """Carry encoded messages for one player.

    The server assigns `player_id` when the connection opens. A network
    transport would implement this same interface.
    """

    player_id: str

    def send(self, request: str) -> str:
        """Deliver an encoded request and return the encoded response."""
        ...

    def on_update(self, listener: Callable[[str], None]) -> None:
        """Receive encoded state pushed because of another player's action."""
        ...

    def close(self) -> None: ...
