"""Server-held character creation."""

import pytest
from direct.showbase.MessengerGlobal import messenger
from direct.showbase.ShowBase import ShowBase
from panda3d.core import loadPrcFileData

from client import GameClient
from client_support import complete_first_page, connect, creation_client
from model.pcclass import PCClass
from protocol import requests
from protocol.views import CreationStage
from rules import character_creation
from server import GameServer


def _rolled(monkeypatch, score=12, client=None, **overrides):
    scores = dict.fromkeys(character_creation.ABILITY_NAMES, score) | overrides
    monkeypatch.setattr(
        character_creation, "roll_base_stats", lambda roll_die=None: scores
    )
    client = client or connect()
    client.send(requests.StartCreation())
    assert client.send(requests.RollAbilities()).accepted
    return client


def _draft(client):
    return client.send(requests.GetCreation()).creation


def _option(options, value):
    return next(option for option in options if option.value == value)


def _score(client, name):
    return next(a.score for a in _draft(client).abilities if a.name == name)


def _refused(client, *attempts):
    before = _draft(client)
    for attempt in attempts:
        response = client.send(attempt)
        assert not response.accepted and response.error, attempt
    assert _draft(client) == before


def test_steps_cannot_be_skipped():
    client = connect()
    assert not client.send(requests.RollAbilities()).accepted
    draft = client.send(requests.StartCreation()).creation
    assert not draft.rolled and not draft.can_continue
    assert not any(o.enabled for o in draft.races + draft.alignments + draft.classes)
    _refused(
        client,
        requests.ChooseRace("Human"),
        requests.ChooseAlignment("Lawful"),
        requests.ChooseGender("Male"),
        requests.SetClass("Fighter", True),
        requests.ConfirmChoices(),
        requests.AdjustAbility("Strength", "up"),
        requests.ConfirmAdjustments(),
        requests.RollHitPoints(),
        requests.ChooseModel("thief"),
        requests.FinishCreation("Cheat"),
    )
    assert not client.state.roster


def test_choices_are_validated(monkeypatch):
    client = _rolled(monkeypatch, 12, Constitution=5)
    _refused(
        client,
        requests.RollAbilities(),
        requests.ChooseRace("Dwarf"),
        requests.ChooseRace("Dragon"),
        requests.ChooseAlignment("Evil"),
        requests.ChooseGender("Other"),
    )
    client.send(requests.ChooseRace("Human"))
    client.send(requests.ChooseAlignment("Lawful"))
    _refused(
        client, requests.SetClass("Assassin", True), requests.SetClass("Knight", True)
    )
    for name in ("Fighter", "Cleric", "Thief"):
        assert client.send(requests.SetClass(name, True)).accepted
    _refused(client, requests.SetClass("MagicUser", True), requests.ConfirmChoices())
    draft = client.send(requests.ChooseGender("Male")).creation
    assert draft.can_continue
    assert [o.value for o in draft.classes if o.selected] == [
        "Cleric",
        "Fighter",
        "Thief",
    ]
    draft = client.send(requests.ChooseAlignment("Neutral")).creation
    assert not any(o.selected for o in draft.classes) and not draft.can_continue


def test_racial_modifiers_stay_in_range(monkeypatch):
    client = _rolled(monkeypatch, 12, Constitution=18, Charisma=3)
    draft = client.send(requests.ChooseRace("HalfOrc")).creation
    scores = {a.name: (a.rolled, a.score) for a in draft.abilities}
    assert scores["Constitution"] == (18, 18) and scores["Charisma"] == (3, 3)
    assert _option(draft.races, "HalfOrc").label == "Half-Orc"


def test_adjustments_trade_two_points_for_one():
    client = creation_client(16)
    _refused(
        client,
        requests.AdjustAbility("Strength", "up"),
        requests.AdjustAbility("Dexterity", "down"),
        requests.AdjustAbility("Luck", "down"),
        requests.ChooseRace("Elf"),
    )
    assert client.send(requests.AdjustAbility("Wisdom", "down")).creation.points == 1
    _refused(
        client, requests.AdjustAbility("Wisdom", "up"), requests.ConfirmAdjustments()
    )
    client.send(requests.AdjustAbility("Strength", "up"))
    assert (_score(client, "Wisdom"), _score(client, "Strength")) == (14, 17)
    client.send(requests.AdjustAbility("Strength", "down"))
    client.send(requests.AdjustAbility("Strength", "up"))
    assert _score(client, "Strength") == 17
    client.send(requests.ResetAdjustments())
    assert _score(client, "Wisdom") == _score(client, "Strength") == 16


def test_finishing_adds_one_complete_character():
    server = GameServer()
    client, other = GameClient(server.connect()), GameClient(server.connect())
    updates = []
    other.subscribe(updates.append)
    for request in (
        requests.StartCreation(),
        requests.RollAbilities(),
        requests.ChooseRace("Human"),
        requests.ChooseAlignment("Neutral"),
        requests.ChooseGender("Male"),
        requests.SetClass("Fighter", True),
        requests.SetClass("Thief", True),
        requests.ConfirmChoices(),
    ):
        assert client.send(request).accepted
    assert not other.send(requests.GetCreation()).accepted
    draft = client.send(requests.ConfirmAdjustments()).creation
    assert draft.stage is CreationStage.ROLL_HP and draft.attack_values
    _refused(client, requests.ResetAdjustments(), requests.ChooseModel("../x"))
    client.send(requests.ChooseModel("thief"))
    hp = client.send(requests.RollHitPoints()).creation.max_hp
    assert hp >= 1
    _refused(
        client,
        requests.RollHitPoints(),
        requests.FinishCreation("   "),
        requests.FinishCreation("x" * 41),
        requests.FinishCreation("\1red\1Bob"),
    )
    assert not updates
    done = client.send(requests.FinishCreation(" Ada "))
    assert done.state.roster[0].id == done.outcome.created_character_id
    assert len(updates) == 1 and other.state.roster[0].name == "Ada"
    assert not client.send(requests.FinishCreation("Ada")).accepted

    (hero,) = server.characters
    assert hero.char_classes == [PCClass.Fighter, PCClass.Thief]
    assert (hero.level, hero.exp_amount, hero.model, hero.max_hp) == (
        [1, 1],
        [0, 0],
        "thief",
        hp,
    )
    assert len(hero.exp_factor) == 2 and hero.attack_values
    assert hero.saving_throws["breath"] is not None


def test_cancel_discards_the_draft():
    client = creation_client()
    assert client.send(requests.CancelCreation()).accepted
    assert not client.send(requests.GetCreation()).accepted


@pytest.fixture
def fsm():
    from master_fsm import MasterFSM

    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    fsm = MasterFSM(base)
    try:
        yield fsm
    finally:
        fsm.request("Off")
        base.destroy()


def test_creation_flow_in_the_running_game(fsm, monkeypatch):
    from direct.gui.DirectGui import DGG

    scores = dict.fromkeys(character_creation.ABILITY_NAMES, 12)
    monkeypatch.setattr(
        character_creation, "roll_base_stats", lambda roll_die=None: scores
    )
    messenger.send("chargen_button_pressed")
    page = fsm.chargen_screen
    assert page.next_button["state"] == DGG.DISABLED
    complete_first_page(page)
    assert page.next_button["state"] == DGG.NORMAL
    page.handle_choice(requests.ChooseRace, "Dwarf")
    assert "Constitution: " + "\1green\1" + "13\2" in page.ability_label["text"]
    assert not any(button["indicatorValue"] for button in page.class_buttons)
    assert page.next_button["state"] == DGG.DISABLED
    fighter = next(b for b in page.class_buttons if b["extraArgs"] == ["Fighter"])
    fighter.commandFunc(None)
    page.handle_first_page_next()
    assert fsm.state == "ChargenP2"

    page = fsm.chargen_screen
    page.adjust_stat("Wisdom", "down")
    page.refresh_ui()
    assert page.points_label["text"] == "Points Available: 1"
    assert page.done_button["state"] == DGG.DISABLED
    page.adjust_stat("Strength", "up")
    page.handle_next_button()
    assert "Strength: +1" in page.modifiers_label["text"]
    assert page.reset_button["state"] == DGG.DISABLED
    page.handle_next_button()
    page.handle_name_submit("x" * 41)
    assert fsm.state == "ChargenP2" and "40" in page.name_label["text"]
    page.handle_name_submit("Ada")
    assert fsm.state == "Main"
    (hero,) = fsm._game.characters
    assert (hero.name, hero.strength, hero.wisdom) == ("Ada", 13, 10)

    messenger.send("chargen_button_pressed")
    fsm.chargen_screen.handle_cancel_button()
    assert fsm.state == "Main"
    assert not fsm.client.send(requests.GetCreation()).accepted
