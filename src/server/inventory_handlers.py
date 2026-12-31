"""Validate inventory, treasure, and shop requests.

IDs resolve only among the characters and items currently in reach, so a
client cannot act on another character's items or on unopened treasure.
"""

from protocol import requests
from protocol.views import Outcome, Phase
from rules import inventory_rules
from rules.inventory_rules import InventoryContext
from server.handlers import Rejected, handles
from server.views import ObjectIds


class InventoryAccess:
    def __init__(self, context: InventoryContext, ids: ObjectIds):
        self.context = context
        self.ids = ids

    def character(self, character_id):
        character = self.ids.find(self.context.characters, character_id)
        if character is None:
            raise Rejected("that character is not available")
        return character

    def carried(self, character, item_id):
        item = self.ids.find(character.inventory.items, item_id, "item")
        if item is None:
            raise Rejected("item is not in this inventory")
        return item

    def offered(self, item_id):
        item = self.ids.find(self.context.available, item_id, "item")
        if item is None:
            raise Rejected("that item is not available")
        return item


def handles_inventory(kind, *phases: Phase):
    """Register a handler whose rule errors are shown to the player."""

    def register(apply):
        def run(game, request):
            try:
                return (
                    apply(InventoryAccess(game.inventory, game.ids), request)
                    or Outcome()
                )
            except ValueError as error:
                raise Rejected(str(error)) from error

        run.__name__ = apply.__name__
        handles(kind, *phases, uses_game=True)(run)
        return apply

    return register


def _carried(access, request):
    character = access.character(request.character_id)
    return character, access.carried(character, request.item_id)


def _offered(access, request):
    character = access.character(request.character_id)
    return character, access.offered(request.item_id)


@handles_inventory(requests.TakeItem)
def take_item(access, request):
    inventory_rules.take(access.context, *_offered(access, request))


@handles_inventory(requests.EquipItem)
def equip_item(access, request):
    inventory_rules.equip(*_carried(access, request))


@handles_inventory(requests.DropItem)
def drop_item(access, request):
    inventory_rules.drop(*_carried(access, request))


@handles_inventory(requests.GiveItem)
def give_item(access, request):
    character, item = _carried(access, request)
    inventory_rules.give(character, access.character(request.recipient_id), item)


@handles_inventory(requests.BuyItem, Phase.DISTRIBUTION)
def buy_item(access, request):
    inventory_rules.buy(access.context, *_offered(access, request))


@handles_inventory(requests.SellItem, Phase.DISTRIBUTION)
def sell_item(access, request):
    inventory_rules.sell(access.context, *_carried(access, request))


@handles_inventory(requests.AppraiseItem, Phase.DISTRIBUTION)
def appraise_item(access, request):
    value = inventory_rules.appraise(access.context, *_carried(access, request))
    return Outcome(appraised_value=value)


@handles_inventory(requests.PoolParty, Phase.DISTRIBUTION)
def pool_party(access, request):
    character = (
        None if request.character_id is None else access.character(request.character_id)
    )
    inventory_rules.pool(access.context, character)


@handles_inventory(requests.ShareGold, Phase.DISTRIBUTION)
def share_gold(access, request):
    inventory_rules.share(access.context)
