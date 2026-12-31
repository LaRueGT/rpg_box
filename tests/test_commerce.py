import json

import pytest

from model.character import Character
from model.game_session import GameSession
from model.item import Item, ItemType
from model.party import Party
from model.shop import ShopDefinition, ShopState
from rules import encounter_data, encounter_rules
from rules.commerce import appraise, buy, pool_gold, pool_items, pool_shop_gold, sell, share_gold
from model.item import EquipmentSlot


def character(gold=0):
    result = Character()
    result.strength = 18
    result.gold = gold
    return result


def test_pool_and_share_preserves_remainder():
    party = Party()
    first, second = character(7), character(4)
    party.add_member(first)
    party.add_member(second)
    assert pool_gold(party) == 11
    assert share_gold(party) == 5
    assert (first.gold, second.gold, party.pooled_gold) == (5, 5, 1)
    party.remove_member(first)
    assert party.size == 1
    party.remove_member(second)
    with pytest.raises(ValueError):
        share_gold(party)
    assert party.pooled_gold == 1


def test_transactions_and_rejections_are_atomic():
    hero = character(20)
    shop = ShopState.create(ShopDefinition((Item("Sword", 1, 5, ItemType.WEAPON),), 3, (ItemType.WEAPON,), 2))
    sword = buy(shop, hero, 0)
    assert (hero.gold, shop.funds) == (15, 8)
    assert sword is not shop.definition.stock[0]
    assert appraise(shop, hero, sword) == 5
    assert (hero.gold, shop.funds) == (13, 10)
    assert sell(shop, hero, sword) == 5
    assert (hero.gold, shop.funds) == (18, 5)
    with pytest.raises(ValueError):
        sell(shop, hero, sword)
    expensive = Item("Sword", 1, 6, ItemType.WEAPON)
    hero.inventory.add(expensive)
    with pytest.raises(ValueError):
        sell(shop, hero, expensive)
    assert expensive in hero.inventory.items
    assert (hero.gold, shop.funds) == (18, 5)
    gem = Item("Gem", 1, 1)
    hero.inventory.add(gem)
    with pytest.raises(ValueError):
        sell(shop, hero, gem)
    hero.gold = 0
    with pytest.raises(ValueError):
        buy(shop, hero, 0)
    with pytest.raises(ValueError):
        appraise(shop, hero, gem)
    assert shop.funds == 5


def test_capacity_and_containers():
    hero = character(20)
    shop = ShopState.create(ShopDefinition((Item("Heavy", 100000, 1),), 0))
    with pytest.raises(ValueError):
        buy(shop, hero, 0)
    assert (hero.gold, shop.funds, len(hero.inventory)) == (20, 0, 0)
    bag = Item("Bag", 1, 1, container_capacity=10)
    hero.inventory.add(bag)
    hero.inventory.add(Item("Gem", 1), container=bag)
    with pytest.raises(ValueError):
        sell(shop, hero, bag)
    assert len(hero.inventory.contents_of(bag)) == 1


def test_shop_loader_and_routing(tmp_path, monkeypatch):
    data = {"encounters": [{"id": "store", "name": "Store", "art": "store", "text": "Welcome", "subtype": "shop", "shop": {"stock": [{"name": "Sword", "gold_value": 4}], "funds": 9, "buys": ["weapon"], "appraisal_fee": 1}, "choices": [{"label": "Enter", "value": "enter", "effects": [{"type": "open_shop"}]}]}], "treasure_tables": []}
    path = tmp_path / "encounters.json"
    path.write_text(json.dumps(data))
    definitions, _ = encounter_data.load_encounters(path)
    monkeypatch.setattr(encounter_data, "ENCOUNTERS", definitions)
    session = GameSession(Party())
    assert encounter_rules.enter_encounter(session, "store")
    assert encounter_rules.resolve_encounter(session, "enter")
    assert session.pending_shop == "store"
    state = session.shop_states["store"]
    assert (state.funds, state.definition.buys, state.definition.appraisal_fee) == (9, (ItemType.WEAPON,), 1)
    session.pending_shop = None
    state.funds = 1
    assert encounter_rules.enter_encounter(session, "store")
    assert encounter_rules.resolve_encounter(session, "enter")
    assert session.shop_states["store"].funds == 1
    del data["encounters"][0]["shop"]
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        encounter_data.load_encounters(path)


def test_pool_items_preserves_equipment_and_container_contents():
    party = Party()
    hero = character(3)
    party.add_member(hero)
    sword = Item("Sword", 1, item_type=ItemType.WEAPON)
    bag = Item("Bag", 1, container_capacity=10)
    gem = Item("Gem", 1)
    hero.inventory.add(sword)
    hero.inventory.equipped[EquipmentSlot.MAIN_HAND] = sword
    hero.inventory.add(bag)
    hero.inventory.add(gem, container=bag)
    pool_items(party)
    assert hero.inventory.items == [sword]
    assert party.pooled_items == [bag, gem]


def test_sharing_and_shop_pool_obey_coin_weight():
    party = Party()
    first, second = character(0), character(100)
    first.inventory.add(Item("Heavy", 1598))
    party.add_member(first)
    party.add_member(second)
    party.pooled_gold = 20
    assert share_gold(party) == 2
    assert (first.gold, second.gold, party.pooled_gold) == (2, 102, 16)
    with pytest.raises(ValueError):
        pool_shop_gold(party, first)
    assert (first.gold, second.gold, party.pooled_gold) == (2, 102, 16)
    pool_shop_gold(party, second)
    assert (first.gold, second.gold, party.pooled_gold) == (0, 120, 0)


def test_appraisal_identifies_magic_only_on_success():
    hero = character(3)
    item = Item("Magic sword", 1, 5, magical=True, identified=False)
    hero.inventory.add(item)
    shop = ShopState.create(ShopDefinition(appraisal_fee=4))
    with pytest.raises(ValueError):
        appraise(shop, hero, item)
    assert not item.identified and hero.gold == 3
    hero.gold = 4
    assert appraise(shop, hero, item) == 5
    assert item.identified and hero.gold == 0


def test_buy_uses_post_payment_weight_and_failed_sale_keeps_equipment():
    hero = character(100)
    hero.inventory.add(Item("Load", 1500))
    shop = ShopState.create(ShopDefinition((Item("Purchase", 50, 50),), 500))
    bought = buy(shop, hero, 0)
    assert hero.encumbrance == 1600
    bought.gold_value = 100
    with pytest.raises(ValueError):
        sell(shop, hero, bought)
    assert bought in hero.inventory.items
    assert (hero.gold, shop.funds) == (50, 550)


def test_pending_shop_blocks_second_transition_without_side_effects(tmp_path, monkeypatch):
    data = {"encounters": [{"id": "store", "name": "Store", "art": "store", "text": "Welcome", "subtype": "shop", "shop": {}, "choices": [{"label": "Enter", "value": "enter", "effects": [{"type": "set_flag", "name": "visited"}, {"type": "open_shop"}]}]}], "treasure_tables": []}
    path = tmp_path / "encounters.json"
    path.write_text(json.dumps(data))
    definitions, _ = encounter_data.load_encounters(path)
    monkeypatch.setattr(encounter_data, "ENCOUNTERS", definitions)
    session = GameSession(Party(), pending_shop="other")
    assert encounter_rules.enter_encounter(session, "store")
    with pytest.raises(ValueError):
        encounter_rules.resolve_encounter(session, "enter")
    assert session.event_flags == {} and session.active_encounter_id == "store"
    assert session.pending_shop == "other" and session.shop_states == {}