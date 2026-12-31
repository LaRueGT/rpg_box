"""The UI's only route to the game: send requests, read the latest state."""

from collections.abc import Callable

from protocol.connection import Connection
from protocol.requests import (
    CompleteCombatTurn,
    EndCombat,
    GetCharacterSheets,
    GetCombatView,
    GetMap,
    GetState,
    Request,
    encode_request,
)
from protocol.views import (
    AdventureState,
    CharacterSheetView,
    CombatView,
    MapView,
    Response,
    decode_response,
    decode_update,
)


type Listener = Callable[[AdventureState], None]


class GameClient:
    def __init__(self, connection: Connection, account_name: str = ""):
        self._connection = connection
        self.account_name = account_name
        self._listeners: list[Listener] = []
        self._maps: dict[str, MapView] = {}
        self.state: AdventureState = self._exchange(GetState()).state
        connection.on_update(self._receive_update)

    @property
    def player_id(self) -> str:
        return self._connection.player_id

    def send(self, request: Request) -> Response:
        """Send a request and keep the state the server returns."""
        response = self._exchange(request)
        self.state = response.state
        return response

    def refresh(self) -> AdventureState:
        return self.send(GetState()).state

    def world_map(self) -> MapView | None:
        """Return the current area's layout, fetching it once."""
        map_id = self.state.map_id
        if map_id is None:
            return None
        if map_id not in self._maps:
            world_map = self.send(GetMap()).world_map
            if world_map is None:
                return None
            self._maps[world_map.id] = world_map
            return world_map
        return self._maps[map_id]

    def character_sheets(self, group="roster") -> tuple[CharacterSheetView, ...]:
        """Fetch current sheets for the whole "roster" or the active "party"."""
        return self.send(GetCharacterSheets(group)).sheets

    def combat_view(self) -> CombatView | None:
        """Fetch placement and turn order for the combat test view."""
        return self.send(GetCombatView()).combat

    def complete_combat_turn(self) -> CombatView | None:
        """Finish the active combatant's turn and return the updated combat."""
        return self.send(CompleteCombatTurn()).combat

    def end_combat(self) -> None:
        """Leave the current combat encounter."""
        self.send(EndCombat())

    def subscribe(self, listener: Listener) -> Callable[[], None]:
        """Call `listener` when the server pushes an update unprompted.

        Returns a function that cancels the subscription.
        """
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def close(self) -> None:
        self._listeners.clear()
        self._connection.close()

    def _exchange(self, request: Request) -> Response:
        return decode_response(self._connection.send(encode_request(request)))

    def _receive_update(self, text: str) -> None:
        state = decode_update(text)
        if state.revision < self.state.revision:
            return
        self.state = state
        for listener in list(self._listeners):
            listener(state)
