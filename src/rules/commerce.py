"""Presentation-neutral gold sharing and shop transactions.

Gold is a non-negative integer balance; each coin weighs one unit.
Prices are per unit; transactions transfer complete item stacks.
"""

from copy import deepcopy
from dataclasses import dataclass

from model.item import Item, ItemType
from rules.encumbrance_rules import carrying_capacity, total_encumbrance


def _amount(value):
    if type(value) is not int or value < 0:
        raise ValueError("gold amounts must be non-negative integers")
    return value


def pool_gold(party):
    """Move all member balances to the party pool."""
    balances = [_amount(member.gold) for member in party.members]
    _amount(party.pooled_gold)
    party.pooled_gold += sum(balances)
    for member in party.members:
        member.gold = 0
    return party.pooled_gold


def share_gold(party):
    """Divide the pool equally; indivisible gold remains in the pool."""
    total = _amount(party.pooled_gold)
    if not party.members:
        raise ValueError("cannot share gold with an empty party")
    for member in party.members:
        _amount(member.gold)
    share = min(total // len(party.members), *(max(0, int(carrying_capacity(member.strength) - total_encumbrance(member.inventory))) for member in party.members))
    for member in party.members:
        member.gold += share
    party.pooled_gold = total - share * len(party.members)
    return share


def pool_items(party):
    """Move all unequipped items into the party pool, flattening containers."""
    for member in party.members:
        equipped = set(item for item in member.inventory.equipped.values() if item is not None)
        for item in list(member.inventory.items):
            if item not in equipped:
                member.inventory.remove(item)
                party.pooled_items.append(item)
    return party.pooled_items


def pool_shop_gold(party, selected):
    """Consolidate all party and pooled gold on the selected member atomically."""
    if selected not in party.members:
        raise ValueError("selected character is not in the party")
    total = _amount(party.pooled_gold) + sum(_amount(member.gold) for member in party.members)
    if total_encumbrance(selected.inventory) - selected.gold + total > carrying_capacity(selected.strength):
        raise ValueError("selected character cannot carry the pooled gold")
    for member in party.members:
        member.gold = 0
    selected.gold = total
    party.pooled_gold = 0
    return total


@dataclass(frozen=True)
class ShopDefinition:
    stock: tuple[Item, ...] = ()
    funds: int | None = None
    buys: tuple[ItemType, ...] = tuple(ItemType)
    appraisal_fee: int | None = None


@dataclass
class ShopState:
    definition: ShopDefinition
    funds: int | None

    @classmethod
    def create(cls, definition):
        return cls(definition, definition.funds)


def _price(item):
    return _amount(item.gold_value) * _amount(item.quantity)


def buy(shop, character, stock_index):
    """Buy a fresh copy from unlimited stock at its listed value."""
    if type(stock_index) is not int or not 0 <= stock_index < len(shop.definition.stock):
        raise ValueError("unknown shop stock index")
    item = deepcopy(shop.definition.stock[stock_index])
    price = _price(item)
    _amount(character.gold)
    if character.gold < price:
        raise ValueError("insufficient character gold")
    if shop.funds is not None:
        _amount(shop.funds)
    character.gold -= price
    try:
        character.inventory.add(item, in_hands=item.is_large_container)
    except Exception:
        character.gold += price
        raise
    if shop.funds is not None:
        shop.funds += price
    return item


def sell(shop, character, item):
    """Sell an owned stack for its listed value, subject to shop funds and policy."""
    if item not in character.inventory.items:
        raise ValueError("item is not in this inventory")
    if item.item_type not in shop.definition.buys:
        raise ValueError("shop does not buy this item type")
    if character.inventory.contents_of(item):
        raise ValueError("empty the container before selling it")
    price = _price(item)
    _amount(character.gold)
    if shop.funds is not None and _amount(shop.funds) < price:
        raise ValueError("insufficient shop funds")
    remaining = [entry for entry in character.inventory.items if entry is not item]
    if total_encumbrance(remaining) + character.gold + price > carrying_capacity(character.strength):
        raise ValueError("character cannot carry the sale proceeds")
    character.inventory.remove(item)
    character.gold += price
    if shop.funds is not None:
        shop.funds -= price
    return price


def appraise(shop, character, item):
    """Pay the optional fee to identify an owned item and learn its value."""
    fee = shop.definition.appraisal_fee
    if fee is None:
        raise ValueError("shop does not offer appraisal")
    _amount(fee)
    if item not in character.inventory.items:
        raise ValueError("item is not in this inventory")
    if not isinstance(item, Item):
        raise ValueError("item cannot be appraised")
    value = _price(item)
    if _amount(character.gold) < fee:
        raise ValueError("insufficient character gold")
    if shop.funds is not None:
        _amount(shop.funds)
        shop.funds += fee
    character.gold -= fee
    item.identified = True
    return value