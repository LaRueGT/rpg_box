"""Player actions on inventories, treasure, and shops.

Each action either completes or raises `ValueError` with a message for the
player, leaving state unchanged.
"""

from copy import deepcopy
from dataclasses import dataclass

from model.character import Character
from model.game_session import GameSession
from model.item import EquipmentSlot, Item, ItemType
from model.party import Party
from model.shop import ShopState
from rules import commerce, equipment_rules


# Unlimited free stock for the menu's item screen when a server enables it.
TEST_SHOP_ITEMS = (
    Item("Dagger", 10, 3, ItemType.WEAPON),
    Item("Sword", 60, 10, ItemType.WEAPON),
    Item("Two-handed sword", 150, 15, ItemType.WEAPON, two_handed=True),
    Item("Leather", 200, 20, ItemType.ARMOR),
    Item("Chainmail", 400, 75, ItemType.ARMOR),
    Item("Plate mail", 500, 60, ItemType.ARMOR),
    Item("Shield", 100, 10, ItemType.SHIELD),
    Item("Ring of protection", 1, 100, ItemType.RING, {"AC": -1}),
    Item(
        "Backpack",
        20,
        5,
        ItemType.MISC,
        container_capacity=400,
        container_size="small",
    ),
)

DEFAULT_SLOTS = {
    ItemType.WEAPON: EquipmentSlot.MAIN_HAND,
    ItemType.ARMOR: EquipmentSlot.BODY_ARMOR,
    ItemType.SHIELD: EquipmentSlot.OFF_HAND,
    ItemType.RING: EquipmentSlot.RING_1,
}


@dataclass(frozen=True)
class InventoryContext:
    """Whose items can be managed now and what is on offer."""

    characters: tuple[Character, ...]
    party: Party | None = None  # Set only while distributing or shopping.
    treasure: list[Item] | None = None
    shop: ShopState | None = None
    free_stock: tuple[Item, ...] = ()

    @property
    def available(self) -> tuple[Item, ...]:
        if self.shop is not None:
            return tuple(self.shop.definition.stock)
        if self.treasure is not None:
            return tuple(self.treasure)
        return self.free_stock


def context_for(session: GameSession, roster=(), test_shop: bool = False):
    """Use pending treasure or a shop; otherwise manage the party or roster."""
    members = tuple(session.party.members)
    if session.pending_shop is not None:
        return InventoryContext(
            members, session.party, shop=session.shop_states[session.pending_shop]
        )
    if session.pending_treasure is not None:
        return InventoryContext(
            members, session.party, treasure=session.pending_treasure
        )
    return InventoryContext(
        members or tuple(roster),
        free_stock=TEST_SHOP_ITEMS if test_shop else (),
    )


def _carry(character, item):
    character.inventory.add(item, in_hands=getattr(item, "is_large_container", False))
    try:
        equipment_rules.validate_encumbrance(character)
    except Exception:
        character.inventory.remove(item)
        raise


def take(context: InventoryContext, character, item) -> Item:
    if context.shop is not None:
        raise ValueError("shop items must be bought")
    if item not in context.available:
        raise ValueError("that item is not available")
    if context.treasure is None:
        item = deepcopy(item)
        _carry(character, item)
        return item
    _carry(character, item)
    context.treasure.remove(item)
    return item


def equip(character, item) -> Item:
    slot = DEFAULT_SLOTS.get(getattr(item, "item_type", None))
    if slot is None:
        raise equipment_rules.EquipmentError("this item cannot be equipped")
    return equipment_rules.equip_item(character, item, slot)


def drop(character, item) -> Item:
    return equipment_rules.drop_item(character, item)


def give(character, recipient, item) -> None:
    if character is recipient:
        raise ValueError("choose another character")
    equipment_rules.transfer_item(character, recipient, item)


def _require_shop(context: InventoryContext) -> ShopState:
    if context.shop is None:
        raise ValueError("there is no shop open")
    return context.shop


def _require_party(context: InventoryContext) -> Party:
    if context.party is None:
        raise ValueError("the party can only pool or share at treasure or a shop")
    return context.party


def price(item) -> int | float:
    return item.gold_value * item.quantity


def buy(context: InventoryContext, character, item) -> Item:
    shop = _require_shop(context)
    for index, stock in enumerate(shop.definition.stock):
        if stock is item:
            return commerce.buy(shop, character, index)
    raise ValueError("that item is not for sale")


def sell(context: InventoryContext, character, item) -> int:
    return commerce.sell(_require_shop(context), character, item)


def appraise(context: InventoryContext, character, item) -> int:
    return commerce.appraise(_require_shop(context), character, item)


def pool(context: InventoryContext, character=None) -> None:
    """Gather gold on one shopper, or gather gold and loose items at treasure."""
    party = _require_party(context)
    if context.shop is not None:
        commerce.pool_shop_gold(party, character)
        return
    commerce.pool_gold(party)
    start = len(party.pooled_items)
    commerce.pool_items(party)
    context.treasure.extend(party.pooled_items[start:])
    del party.pooled_items[start:]


def share(context: InventoryContext) -> int:
    party = _require_party(context)
    if not party.members:
        raise ValueError("cannot share gold with an empty party")
    commerce.pool_gold(party)
    return commerce.share_gold(party)
