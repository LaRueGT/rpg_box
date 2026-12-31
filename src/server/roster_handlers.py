"""Validate party assignment and deletion, and serve character sheets."""

from dataclasses import dataclass, field

from model.game_session import GameSession
from protocol import requests
from protocol.views import Outcome
from rules import party_rules
from rules.character_creation import CharacterDraft
from rules.inventory_rules import InventoryContext
from server import views
from server.handlers import Rejected, Reply, handles


@dataclass
class DraftSlot:
    """The character draft belonging to one connection."""

    draft: CharacterDraft | None = None


@dataclass(frozen=True)
class GameAccess:
    """Server state beyond the session, for handlers that need it."""

    session: GameSession
    roster: list
    ids: views.ObjectIds
    inventory: InventoryContext
    slot: DraftSlot = field(default_factory=DraftSlot)
    sandbox: object | None = None

    def roster_characters(self, character_ids) -> list:
        chosen = [self.ids.find(self.roster, wanted) for wanted in character_ids]
        if any(character is None for character in chosen):
            raise Rejected("that character is not in the roster")
        return chosen


def _apply(rule, game: GameAccess, request) -> Outcome:
    chosen = game.roster_characters(request.character_ids)
    try:
        rule(game.roster, game.session.party, chosen)
    except ValueError as error:
        raise Rejected(str(error)) from error
    return Outcome()


@handles(requests.AssignParty, uses_game=True)
def assign_party(game, request):
    return _apply(party_rules.assign_party, game, request)


@handles(requests.DeleteCharacters, uses_game=True)
def delete_characters(game, request):
    return _apply(party_rules.delete_characters, game, request)


@handles(requests.GetCharacterSheets, read_only=True, uses_game=True)
def get_character_sheets(game, request):
    group = game.session.party.members if request.group == "party" else game.roster
    return Reply(sheets=tuple(views.sheet_view(c, game.ids) for c in group))
