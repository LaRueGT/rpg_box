"""Saving-throw categories shared by characters and encounter hazards."""

from enum import StrEnum


class SavingThrow(StrEnum):
    DEATH_POISON = "death_poison"
    WANDS = "wands"
    PARALYSIS_PETRIFY = "paralysis_petrify"
    BREATH = "breath"
    SPELLS_RODS_STAVES = "spells_rods_staves"
