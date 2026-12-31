from types import SimpleNamespace

from master_fsm import MasterFSM
from model.game_session import GameSession
from model.party import Party
from rules import adventure, encounter_rules


def test_chest_resolution_distribution_and_resume(monkeypatch):
    party = Party()
    party.members.append(object())
    session = GameSession(party, area_id=adventure.FIRST_ROOM_ID, position=(2, 2))
    assert encounter_rules.enter_encounter(session, "first_room_treasure")
    requests = []
    fsm = SimpleNamespace(game_session=session, adventure_party=party, request=requests.append)
    monkeypatch.setattr("adventure_fsm.ensure_textures", lambda: None)

    MasterFSM.handle_encounter_choice(fsm, "open")
    assert requests == ["TreasureManagement"]
    assert any(item.name == "Dagger" for item in session.pending_treasure)
    pending = session.pending_treasure
    MasterFSM.main_begin_adventuring(fsm)
    assert requests[-1] == "TreasureManagement"
    assert session.pending_treasure is pending

    MasterFSM.handle_treasure_done(fsm)
    assert session.pending_treasure is None
    assert requests[-1] == "Exploration"
    assert session.position == (2, 2)
    assert encounter_rules.enter_encounter(session, "first_room_treasure") is None


def test_empty_treasure_still_routes_to_distribution(monkeypatch):
    party = Party()
    party.members.append(object())
    session = GameSession(party, area_id=adventure.FIRST_ROOM_ID, pending_treasure=[])
    requests = []
    fsm = SimpleNamespace(game_session=session, adventure_party=party, request=requests.append)
    monkeypatch.setattr("adventure_fsm.ensure_textures", lambda: None)
    MasterFSM.main_begin_adventuring(fsm)
    assert requests == ["TreasureManagement"]


def test_shop_screen_entry_resume_and_exit(monkeypatch):
    party = Party()
    party.members.append(object())
    shop = object()
    session = GameSession(party, area_id=adventure.FIRST_ROOM_ID,
                          pending_shop="store", shop_states={"store": shop})
    requests, calls = [], []
    fsm = SimpleNamespace(game_session=session, adventure_party=party,
                          request=requests.append, accept=lambda *args: None,
                          base_window=None, ui=None, handle_treasure_done=lambda: None)
    monkeypatch.setattr("adventure_fsm.ensure_textures", lambda: None)
    monkeypatch.setattr(encounter_rules, "resolve_encounter", lambda session, choice: True)
    monkeypatch.setattr("adventure_fsm.item_management_page.ItemManagement",
                        lambda *args, **kwargs: SimpleNamespace(display=lambda: calls.append(kwargs)))

    MasterFSM.handle_encounter_choice(fsm, "enter")
    MasterFSM.main_begin_adventuring(fsm)
    assert requests == ["TreasureManagement", "TreasureManagement"]
    MasterFSM.enterTreasureManagement(fsm)
    assert calls[0]["shop"] is shop and calls[0]["party"] is party
    MasterFSM.handle_treasure_done(fsm)
    assert session.pending_shop is None and session.shop_states["store"] is shop
    assert requests[-1] == "Exploration"