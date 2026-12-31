"""Combat round timing and individual initiative order."""

from client_support import connect, party_of, room_session
from model.character import Character
from protocol import requests
from rules import combat_rules
from rules.combat_rules import CombatantSeed


def scripted(*values):
    remaining = iter(values)
    return lambda low, high: next(remaining)


def test_round_length_is_ten_seconds():
    assert combat_rules.ROUND_SECONDS == 10


def test_initiative_orders_highest_roll_first():
    order, rolls = combat_rules.roll_initiative(
        ("a", "b", "c"), scripted(2, 6, 4)
    )
    assert order == ("b", "c", "a")
    assert rolls == {"a": (2,), "b": (6,), "c": (4,)}


def test_initiative_ties_are_broken_by_repeat_rolls():
    order, rolls = combat_rules.roll_initiative(
        ("a", "b", "c"), scripted(5, 5, 3, 2, 6)
    )
    assert order == ("b", "a", "c")
    assert rolls["a"] == (5, 2)
    assert rolls["b"] == (5, 6)
    assert rolls["c"] == (3,)


def test_initiative_repeats_rerolls_until_ties_clear():
    order, rolls = combat_rules.roll_initiative(
        ("a", "b"), scripted(4, 4, 1, 1, 3, 5)
    )
    assert order == ("b", "a")
    assert rolls["a"] == (4, 1, 3)
    assert rolls["b"] == (4, 1, 5)


def test_complete_turn_advances_then_starts_a_new_round():
    session = room_session(party_of(Character()))
    session.party.members[0].name = "Hero"
    combat_rules.start_combat(
        session,
        (CombatantSeed("hero", "Hero", "fighter", "character"),),
    )
    first = session.combat.active_combatant_id
    combat_rules.complete_turn(session)
    assert session.combat.active_combatant_id != first
    combat_rules.complete_turn(session)
    assert session.combat.round_number == 2
    assert session.combat.turn_index == 0
    assert session.combat.active_combatant_id == session.combat.turn_order[0]


def test_combat_requests_start_advance_and_end_the_fight():
    session = room_session(party_of())
    client = connect(session, list(session.party.members))
    combat = client.combat_view()
    assert combat.round_number == 1
    assert combat.round_seconds == 10
    assert len(combat.turn_order) == 2
    assert combat.active_combatant_id == combat.turn_order[0]
    assert "Turn order:" in combat.log

    advanced = client.complete_combat_turn()
    assert advanced.active_combatant_id == combat.turn_order[1]

    client.end_combat()
    assert session.combat is None
    restarted = client.combat_view()
    assert restarted.round_number == 1
    assert session.combat is not None
    assert client.send(requests.CompleteCombatTurn()).accepted
