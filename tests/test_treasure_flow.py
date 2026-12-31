from types import SimpleNamespace

from client_support import FsmStub, party_of
from model.game_session import GameSession
from model.shop import ShopDefinition, ShopState
from protocol.views import InventoryMode
from rules import adventure, encounter_rules


def test_chest_resolution_distribution_and_resume(monkeypatch):
    session = GameSession(party_of(), area_id=adventure.FIRST_ROOM_ID, position=(2, 2))
    assert encounter_rules.enter_encounter(session, "first_room_treasure")
    fsm = FsmStub(session)
    monkeypatch.setattr("adventure_fsm.ensure_textures", lambda: None)

    fsm.handle_encounter_choice("open")
    assert fsm.requests == ["TreasureManagement"]
    assert any(item.name == "Dagger" for item in session.pending_treasure)
    pending = session.pending_treasure
    fsm.main_begin_adventuring()
    assert fsm.requests[-1] == "TreasureManagement"
    assert session.pending_treasure is pending

    fsm.handle_treasure_done()
    assert session.pending_treasure is None
    assert fsm.requests[-1] == "Exploration"
    assert session.position == (2, 2)
    assert encounter_rules.enter_encounter(session, "first_room_treasure") is None


def test_empty_treasure_still_routes_to_distribution(monkeypatch):
    session = GameSession(party_of(), area_id=adventure.FIRST_ROOM_ID, pending_treasure=[])
    fsm = FsmStub(session)
    monkeypatch.setattr("adventure_fsm.ensure_textures", lambda: None)
    fsm.main_begin_adventuring()
    assert fsm.requests == ["TreasureManagement"]


def test_shop_screen_entry_resume_and_exit(monkeypatch):
    party = party_of()
    shop = ShopState.create(ShopDefinition())
    session = GameSession(party, area_id=adventure.FIRST_ROOM_ID,
                          active_encounter_id="test_guard", shop_states={"store": shop})
    calls = []
    fsm = FsmStub(session)
    monkeypatch.setattr("adventure_fsm.ensure_textures", lambda: None)

    def open_shop(session, choice):
        session.active_encounter_id = None
        session.pending_shop = "store"
        return True

    monkeypatch.setattr(encounter_rules, "resolve_encounter", open_shop)
    monkeypatch.setattr("adventure_fsm.item_management_page.ItemManagement",
                        lambda base, ui, client, **kwargs: SimpleNamespace(
                            display=lambda: calls.append((client.state.inventory, kwargs))))

    fsm.handle_encounter_choice("enter")
    fsm.main_begin_adventuring()
    assert fsm.requests == ["TreasureManagement", "TreasureManagement"]
    fsm.enterTreasureManagement()
    inventory, options = calls[0]
    assert inventory.mode is InventoryMode.SHOP and len(inventory.characters) == 1
    assert options["done_event"] == "treasure_done"
    fsm.handle_treasure_done()
    assert session.pending_shop is None and session.shop_states["store"] is shop
    assert fsm.requests[-1] == "Exploration"
