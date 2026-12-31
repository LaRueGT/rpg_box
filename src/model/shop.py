"""Authored shop definitions and per-session shop state."""

from dataclasses import dataclass

from model.item import Item, ItemType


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
