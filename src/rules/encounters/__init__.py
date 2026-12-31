"""Rules for each encounter subtype, one module per type.

Every type module defines `SUBTYPE`, `enter`, and `resolve`. Modules that own
choice effects also list them in `EFFECTS` and the runnable subset in
`SUPPORTED_EFFECTS`; runnable effects are handled by `prepare_effects`.
"""

from model.encounter import Encounter
from rules.encounters import (
    character,
    combat,
    drama_roll,
    generic,
    shop,
    trap,
    treasure,
)


ENCOUNTER_TYPES = {
    module.SUBTYPE: module
    for module in (generic, treasure, character, combat, trap, shop, drama_roll)
}
# Effects are prepared in this order, so a blocked shop fails before any
# treasure is rolled.
EFFECT_OWNERS = (shop, treasure, trap, character, combat)


def rules_for(encounter: Encounter):
    """Return the module for an encounter's subtype, defaulting to generic."""
    return ENCOUNTER_TYPES.get(encounter.subtype, generic)
