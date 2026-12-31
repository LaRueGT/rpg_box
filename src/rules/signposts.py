"""Decorative signs that mark selected encounters on a map.

Only encounters listed here are revealed to clients ahead of time.
"""

from dataclasses import dataclass

from model.world_map import WorldMap


# Encounter ID, displayed label, offset from cell center, and heading.
ENCOUNTER_SIGNPOSTS = (
    ("test_guard", "Test Character", (3, 0), 0),
    ("first_room_treasure", "Treasure", (3, 0), 0),
    ("rocks_fall", "Rocks Fall", (3, 0), 0),
    ("test_coinflip", "Coin Flip", (3, 0), 0),
    ("test_d4", "D4 Roll", (3, 0), 0),
    ("test_d6", "D6 Roll", (3, 0), 0),
    ("test_d8", "D8 Roll", (3, 0), 0),
    ("test_d10", "D10 Roll", (3, 0), 0),
    ("test_d12", "D12 Roll", (3, 0), 0),
    ("test_d20", "D20 Roll", (3, 0), 0),
    ("test_percentile", "Percentile", (3, 0), 0),
)


@dataclass(frozen=True)
class Signpost:
    id: str
    label: str
    position: tuple[int, int]
    offset: tuple[float, float]
    heading: float


def signposts_for(world_map: WorldMap) -> tuple[Signpost, ...]:
    """Place a sign in each cell that holds a marked encounter."""
    signs = []
    for encounter_id, label, offset, heading in ENCOUNTER_SIGNPOSTS:
        for cell in world_map.cells:
            discoveries = (
                obj.search.encounter_id for obj in cell.objects if obj.search
            )
            if cell.encounter_id == encounter_id or encounter_id in discoveries:
                signs.append(
                    Signpost(encounter_id, label, cell.position, tuple(offset), heading)
                )
    return tuple(signs)
