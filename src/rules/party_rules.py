"""Rules for choosing the active party and removing characters from the roster."""

from model.character import Character
from model.party import Party


MAX_PARTY_SIZE = 6


def _check(roster: list[Character], chosen: list[Character]) -> None:
    if len({id(character) for character in chosen}) != len(chosen):
        raise ValueError("a character was chosen more than once")
    if any(character not in roster for character in chosen):
        raise ValueError("that character is not in the roster")


def assign_party(
    roster: list[Character], party: Party, chosen: list[Character]
) -> None:
    """Replace the party's members, keeping roster order."""
    _check(roster, chosen)
    if len(chosen) > MAX_PARTY_SIZE:
        raise ValueError(f"a party holds at most {MAX_PARTY_SIZE} characters")
    party.members = [character for character in roster if character in chosen]


def delete_characters(
    roster: list[Character], party: Party, chosen: list[Character]
) -> None:
    """Remove characters that are outside the active party."""
    _check(roster, chosen)
    if any(character in party.members for character in chosen):
        raise ValueError("remove a character from the party before deleting it")
    roster[:] = [character for character in roster if character not in chosen]
