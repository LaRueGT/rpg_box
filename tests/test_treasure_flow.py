from types import SimpleNamespace

from master_fsm import MasterFSM
from model.game_session import GameSession
from model.party import Party
from rules import adventure, encounters


def test_chest_resolution_distribution_and_resume(monkeypatch):
    party = Party()
    party.members.append(object())
    session = GameSession(party, area_id=adventure.FIRST_ROOM_ID, position=(2, 2))
    assert encounters.enter_encounter(session, "first_room_treasure")
    requests = []
    fsm = SimpleNamespace(game_session=session, adventure_party=party, request=requests.append)
    monkeypatch.setattr("master_fsm.ensure_textures", lambda: None)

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
    assert encounters.enter_encounter(session, "first_room_treasure") is None


def test_empty_treasure_still_routes_to_distribution(monkeypatch):
    party = Party()
    party.members.append(object())
    session = GameSession(party, area_id=adventure.FIRST_ROOM_ID, pending_treasure=[])
    requests = []
    fsm = SimpleNamespace(game_session=session, adventure_party=party, request=requests.append)
    monkeypatch.setattr("master_fsm.ensure_textures", lambda: None)
    MasterFSM.main_begin_adventuring(fsm)
    assert requests == ["TreasureManagement"]