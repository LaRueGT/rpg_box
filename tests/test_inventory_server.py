"""Server-side validation of inventory, treasure, and shop requests."""

import json

import pytest

from client import GameClient
from client_support import FsmStub, party_of, room_session
from model.character import Character
from model.item import EquipmentSlot, Item, ItemType
from model.party import Party
from model.shop import ShopDefinition, ShopState
from protocol import requests
from protocol.views import InventoryMode
from rules import equipment_rules
from server import GameServer


def _connect(session, roster=None, **options):
    return GameClient(GameServer(session, roster, **options).connect())


def _shop_session(party, *stock, **options):
    shop = ShopState.create(ShopDefinition(stock, **options))
    return room_session(party, pending_shop="store", shop_states={"store": shop})


def test_free_items_require_the_test_shop_option():
    session = room_session(party_of())
    inventory = _connect(session).state.inventory
    assert inventory.mode is InventoryMode.MANAGE and not inventory.available
    inventory = _connect(session, test_shop=True).state.inventory
    assert inventory.mode is InventoryMode.TEST_SHOP and inventory.available


def test_roster_is_managed_only_without_a_party():
    reserve = Character()
    reserve.name = "Reserve"
    session = room_session(Party())
    client = _connect(session, [reserve])
    (carrier,) = client.state.inventory.characters
    assert carrier.name == "Reserve"
    session.party.add_member(Character())
    assert not client.send(requests.DropItem(carrier.id, "item-1")).accepted


def test_items_cannot_be_reached_through_another_character():
    owner, other = Character(), Character()
    gem = owner.inventory.add(Item("Gem", 1))
    client = _connect(room_session(party_of(owner, other), pending_treasure=[]))
    first, second = client.state.inventory.characters
    item_id = first.items[0].id
    for request in (
        requests.DropItem(second.id, item_id),
        requests.EquipItem(second.id, item_id),
        requests.GiveItem(second.id, item_id, first.id),
        requests.GiveItem(first.id, item_id, first.id),
        requests.GiveItem(first.id, item_id, "character-999"),
        requests.TakeItem(second.id, item_id),
        requests.SellItem(first.id, item_id),
    ):
        response = client.send(request)
        assert not response.accepted and response.error
    assert owner.inventory.items == [gem] and not other.inventory.items


def test_item_ids_survive_moves_and_closed_treasure_is_out_of_reach():
    first, second = Character(), Character()
    session = room_session(
        party_of(first, second), pending_treasure=[Item("Gem", 1), Item("Key", 1)]
    )
    client = _connect(session)
    inventory = client.state.inventory
    gem, key = (item.id for item in inventory.available)
    a, b = (carrier.id for carrier in inventory.characters)
    client.send(requests.TakeItem(a, gem))
    moved = client.send(requests.GiveItem(a, gem, b)).state.inventory
    assert moved.characters[1].items[0].id == gem
    client.send(requests.FinishDistribution())
    assert not client.send(requests.TakeItem(a, key)).accepted


def test_shop_stock_cannot_be_taken_for_free():
    hero = Character()
    session = _shop_session(party_of(hero), Item("Gem", 1, 4))
    client = _connect(session, test_shop=True)
    inventory = client.state.inventory
    assert inventory.available[0].price == 4
    carrier = inventory.characters[0].id
    assert not client.send(
        requests.TakeItem(carrier, inventory.available[0].id)
    ).accepted
    assert not client.send(requests.PoolParty()).accepted
    assert not hero.inventory.items


@pytest.mark.parametrize(
    "request_",
    [requests.ShareGold(), requests.PoolParty(), requests.BuyItem("a", "b")],
)
def test_trading_is_refused_outside_distribution(request_):
    assert not _connect(room_session(party_of())).send(request_).accepted


def test_hidden_item_details_are_not_sent():
    hero = Character()
    hero.inventory.add(
        Item(
            "Odd ring",
            1,
            777,
            ItemType.RING,
            {"AC": -3},
            magical=True,
            identified=False,
        )
    )
    connection = GameServer(room_session(party_of(hero))).connect()
    text = connection.send(json.dumps({"type": "get_state", "body": {}}))
    assert "Odd ring" in text
    assert "777" not in text and "magical" not in text and "AC" not in text


def test_failed_transfer_restores_placement():
    source, target = Character(), Character()
    sword = source.inventory.add(Item("Sword", 10, item_type=ItemType.WEAPON))
    bag = source.inventory.add(Item("Bag", 1, container_capacity=10))
    gem = source.inventory.add(Item("Gem", 1), container=bag)
    equipment_rules.equip_item(source, sword, EquipmentSlot.MAIN_HAND)
    target.inventory.add(Item("Load", 1600))
    for item in (sword, gem):
        with pytest.raises(ValueError):
            equipment_rules.transfer_item(source, target, item)
    assert source.inventory.items == [sword, bag, gem]
    assert source.inventory.location_of(sword) is EquipmentSlot.MAIN_HAND
    assert source.inventory.location_of(gem) is bag


def test_large_containers_can_be_given():
    source, target = Character(), Character()
    chest = Item("Chest", 10, container_capacity=20, container_size="large")
    source.inventory.add(chest, in_hands=True)
    equipment_rules.transfer_item(source, target, chest)
    assert chest in target.inventory.item_hands


def test_menu_items_lead_to_unfinished_distribution():
    session = room_session(party_of())
    fsm = FsmStub(session, main_item_management=lambda: fsm.request("ItemManagement"))
    fsm.handle_items_requested()
    session.pending_treasure = []
    fsm.handle_items_requested()
    assert fsm.requests == ["ItemManagement", "TreasureManagement"]


def test_treasure_screen_in_the_running_game():
    from direct.showbase.MessengerGlobal import messenger
    from direct.showbase.ShowBase import ShowBase
    from panda3d.core import loadPrcFileData

    from local_game import LocalGame
    from master_fsm import MasterFSM

    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    fsm = None
    try:
        hero = Character()
        game = LocalGame(
            room_session(party_of(hero), pending_treasure=[Item("Gem", 1)])
        )
        other = GameClient(game._server.connect())
        fsm = MasterFSM(base, game)
        fsm.main_begin_adventuring()
        assert fsm.state == "TreasureManagement"
        page = fsm.item_page
        inventory = other.state.inventory
        other.send(
            requests.TakeItem(inventory.characters[0].id, inventory.available[0].id)
        )
        page.refresh()
        assert fsm.item_page is page and any(
            widget["text"] == "Gem"
            for name, widget in page.layout_loader.widgets.items()
            if name.endswith(".label")
        )
        messenger.send("escape")
        assert fsm.state == "Exploration" and fsm.item_page is None
    finally:
        if fsm is not None:
            fsm.request("Off")
        base.destroy()
