"""Dispatch from encounter subtypes and effects to their rules modules."""

from dataclasses import replace
import typing

import pytest

from model.encounter import ENCOUNTER_SUBTYPES, Choice, Effect, Recruit, SetFlag
from model.game_session import GameSession
from model.party import Party
from rules import encounter_data, encounter_rules
from rules.encounters import EFFECT_OWNERS, ENCOUNTER_TYPES, rules_for, shared


def test_every_subtype_has_its_own_module():
    assert set(ENCOUNTER_TYPES) == set(ENCOUNTER_SUBTYPES)
    for subtype, module in ENCOUNTER_TYPES.items():
        assert module.__name__ == f"rules.encounters.{subtype}"


def test_every_effect_has_exactly_one_owner():
    owned = [*shared.SHARED_EFFECTS]
    for owner in EFFECT_OWNERS:
        owned.extend(owner.EFFECTS)
        assert set(owner.SUPPORTED_EFFECTS) <= set(owner.EFFECTS)
        if owner.SUPPORTED_EFFECTS:
            assert callable(owner.prepare_effects)
    assert sorted(owned, key=str) == sorted(typing.get_args(Effect), key=str)


def _install(monkeypatch, **changes):
    definition = replace(
        encounter_data.ENCOUNTERS["test_guard"], id="custom", **changes
    )
    monkeypatch.setitem(encounter_data.ENCOUNTERS, definition.id, definition)
    return definition


@pytest.mark.parametrize(
    "subtype", ["generic", "treasure", "character", "combat", "trap"]
)
def test_entry_and_resolution_use_the_subtype_module(monkeypatch, subtype):
    definition = _install(monkeypatch, subtype=subtype)
    module = rules_for(definition)
    calls = []
    monkeypatch.setattr(module, "enter", lambda *args: calls.append("enter"))
    monkeypatch.setattr(
        module, "resolve", lambda *args: calls.append("resolve") or True
    )
    session = GameSession(Party())
    assert encounter_rules.enter_encounter(session, "custom") is definition
    assert encounter_rules.resolve_encounter(session, "resolve")
    assert calls == ["enter", "resolve"]


def test_character_recruitment_is_rejected_before_other_effects(monkeypatch):
    choice = Choice("Join", "join", (SetFlag("met"), Recruit("guide")))
    _install(monkeypatch, subtype="character", choices=(choice,))
    session = GameSession(Party())
    encounter_rules.enter_encounter(session, "custom")
    with pytest.raises(NotImplementedError):
        encounter_rules.resolve_encounter(session, "join")
    assert session.event_flags == {} and session.active_encounter_id == "custom"
