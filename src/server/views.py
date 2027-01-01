"""Build the client-visible views of authoritative game state.

Copy fields one at a time so that new model fields stay private by default.
"""

from dataclasses import replace

from model.encounter import Encounter
from model.game_session import GameSession
from model.world_map import WorldMap
from protocol.views import (
    AbilityView,
    AdventureState,
    CampView,
    CarrierView,
    CharacterSheetView,
    ChoiceView,
    DramaRollResultView,
    DramaRollSpecView,
    EncounterView,
    EquipmentView,
    InventoryMode,
    InventoryView,
    ItemView,
    MapCellView,
    MapObjectView,
    CombatantView,
    CombatView,
    MapView,
    MemberView,
    Phase,
    ScenePage,
    SceneView,
    SignpostView,
)
from rules import (
    ability_rules,
    adventure,
    adventure_flow,
    camp_rules,
    character_creation,
    combat_rules,
    encounter_data,
    inventory_rules,
    leveling_rules,
    party_rules,
    signposts,
)


class ObjectIds:
    """Give each character and item a stable ID for the life of the server."""

    def __init__(self):
        # Holding each object keeps its `id()` from being reused.
        self._ids: dict[int, tuple[object, str]] = {}

    def id_for(self, obj, kind: str = "character") -> str:
        entry = self._ids.get(id(obj))
        if entry is None:
            entry = self._ids[id(obj)] = (obj, f"{kind}-{len(self._ids) + 1}")
        return entry[1]

    def find(self, candidates, wanted: str, kind: str = "character"):
        """Return the candidate with this ID, or None."""
        return next(
            (obj for obj in candidates if self.id_for(obj, kind) == wanted), None
        )


def scene_view(scene: dict) -> SceneView:
    return SceneView(
        pages=tuple(
            ScenePage(text=page.get("text", ""), art=page.get("art"))
            for page in scene["pages"]
        ),
        choices=tuple(
            ChoiceView(choice["label"], choice["value"])
            for choice in scene.get("choices", ())
        ),
        show_choices_immediately=bool(scene.get("show_choices_immediately", False)),
    )


def _encounter_scene(session: GameSession, encounter: Encounter) -> SceneView:
    scene = scene_view(encounter.scene())
    if not session.encounter_report:
        return scene
    first, *rest = scene.pages
    first = replace(first, text=first.text + "\n" + session.encounter_report)
    return replace(scene, pages=(first, *rest))


def _member_view(member, ids: ObjectIds) -> MemberView:
    try:
        armor_class = member.armor_class
    except (AttributeError, TypeError, ValueError):
        armor_class = None
    model = getattr(member, "model", None)
    if not isinstance(model, str) or not model:
        model = "fighter"
    return MemberView(
        id=ids.id_for(member),
        name=member.name or "",
        current_hp=member.current_hp,
        max_hp=member.max_hp,
        armor_class=armor_class,
        model=model,
    )


def _modifier(rule, score) -> int | None:
    try:
        return rule(score)
    except (TypeError, ValueError):
        return None


def sheet_view(character, ids: ObjectIds) -> CharacterSheetView:
    saves = (
        leveling_rules.saving_throws_for(character)
        if character.char_classes
        else character.saving_throws
    )
    abilities = []
    for name, attribute in character_creation.ABILITY_ATTRS.items():
        score = getattr(character, attribute)
        abilities.append(
            AbilityView(name, score, _modifier(ability_rules.ability_modifier, score))
        )
    return CharacterSheetView(
        member=_member_view(character, ids),
        race=str(character.char_race) if character.char_race else None,
        alignment=str(character.char_alignment) if character.char_alignment else None,
        classes=tuple(str(value) for value in character.char_classes),
        levels=tuple(character.level),
        thaco=character.thaco,
        melee_bonus=_modifier(
            ability_rules.strength_melee_modifier, character.strength
        ),
        missile_bonus=_modifier(
            ability_rules.dexterity_missile_modifier, character.dexterity
        ),
        abilities=tuple(abilities),
        saving_throws={str(key): value for key, value in saves.items()},
        equipment=tuple(
            EquipmentView(slot.value, item.name if item else None)
            for slot, item in character.inventory.equipped.items()
        ),
        encumbrance=character.encumbrance,
        carrying_capacity=character.carrying_capacity,
        movement_rate=character.movement_rate,
    )


def _encounter_view(session: GameSession, encounter: Encounter) -> EncounterView:
    spec_view = result_view = None
    spec = encounter.drama_roll
    if spec is not None:
        spec_view = (
            DramaRollSpecView(spec.die, True, spec.target, spec.comparison)
            if spec.reveal_target
            else DramaRollSpecView(spec.die, False)
        )
        result = session.drama_roll_result
        if result is not None:
            result_view = DramaRollResultView(
                result.die, result.value, result.success, result.roll_text
            )
    return EncounterView(
        encounter.id,
        encounter.name,
        encounter.text,
        spec_view,
        result_view,
        encounter.subtype,
    )


def _location(character, item) -> str:
    location = character.inventory.location_of(item)
    # Slots and carrying places are strings; a container is an item.
    return str(location) if isinstance(location, str) else location.name


def inventory_view(context: inventory_rules.InventoryContext, ids: ObjectIds):
    if context.shop is not None:
        mode = InventoryMode.SHOP
    elif context.treasure is not None:
        mode = InventoryMode.TREASURE
    elif context.free_stock:
        mode = InventoryMode.TEST_SHOP
    else:
        mode = InventoryMode.MANAGE
    return InventoryView(
        mode=mode,
        characters=tuple(
            CarrierView(
                id=ids.id_for(character),
                name=character.name or "",
                items=tuple(
                    ItemView(
                        ids.id_for(item, "item"),
                        item.name,
                        location=_location(character, item),
                    )
                    for item in character.inventory.items
                ),
                encumbrance=character.encumbrance,
                carrying_capacity=character.carrying_capacity,
                movement_rate=character.movement_rate,
                gold=character.gold,
            )
            for character in context.characters
        ),
        available=tuple(
            ItemView(
                ids.id_for(item, "item"),
                item.name,
                price=inventory_rules.price(item) if context.shop is not None else None,
            )
            for item in context.available
        ),
        pooled_gold=context.party.pooled_gold if context.party is not None else None,
        can_appraise=context.shop is not None
        and context.shop.definition.appraisal_fee is not None,
    )


def adventure_state(
    session: GameSession,
    ids: ObjectIds,
    revision: int,
    inventory: InventoryView = InventoryView(),
    roster=(),
) -> AdventureState:
    phase = adventure_flow.current_phase(session)
    world_map = adventure.map_for_session(session)
    encounter = encounter_data.ENCOUNTERS.get(session.active_encounter_id)
    if encounter is not None and (phase is Phase.ENCOUNTER or world_map is None):
        scene = _encounter_scene(session, encounter)
    else:
        scene = scene_view(adventure.scene_for_session(session))
    return AdventureState(
        revision=revision,
        phase=phase,
        area_id=session.area_id,
        map_id=world_map.id if world_map is not None else None,
        position=tuple(session.position),
        facing=session.facing,
        time_display=session.time_display,
        party=tuple(_member_view(member, ids) for member in session.party.members),
        scene=scene,
        search_targets=tuple(
            ChoiceView(label, value)
            for label, value in adventure.search_options(session)
        )
        if phase is Phase.EXPLORATION
        else (),
        encounter=_encounter_view(session, encounter)
        if encounter is not None
        else None,
        camp=CampView(camp_rules.is_safe_rest_area(session))
        if phase is Phase.CAMP
        else None,
        inventory=inventory,
        roster=tuple(_member_view(character, ids) for character in roster),
        max_party_size=party_rules.MAX_PARTY_SIZE,
    )


def combat_party_seeds(session: GameSession, ids: ObjectIds):
    """Return character identities for combat, or a placeholder for an empty party."""
    members = session.party.members
    if not members:
        return (
            combat_rules.CombatantSeed(
                combat_rules.PLACEHOLDER_PARTY_ID, "Party", "fighter", "character"
            ),
        )
    seeds = []
    for member in members:
        model = getattr(member, "model", None)
        if not isinstance(model, str) or not model:
            model = "fighter"
        seeds.append(
            combat_rules.CombatantSeed(
                ids.id_for(member),
                member.name or "Unnamed",
                model,
                "character",
            )
        )
    return tuple(seeds)


def combat_view(session: GameSession, ids: ObjectIds) -> CombatView | None:
    """Return the active combat, starting one if needed, or None without a map."""
    world_map = adventure.map_for_session(session)
    if world_map is None:
        return None
    if session.combat is None:
        combat_rules.start_combat(session, combat_party_seeds(session, ids))
    combat = session.combat
    members = session.party.members
    party = tuple(_member_view(member, ids) for member in members)
    members_by_id = {member.id: member for member in party}
    return CombatView(
        area_id=session.area_id,
        position=tuple(session.position),
        party=party,
        party_squares=combat.party_squares,
        opponent_square=combat.opponent_square,
        map=map_view(world_map),
        combatants=tuple(
            CombatantView(
                id=combatant.id,
                name=combatant.name,
                side=combatant.side,
                square=combatant.square,
                model=combatant.model,
                initiative_rolls=combatant.initiative_rolls,
                current_hp=getattr(members_by_id.get(combatant.id), "current_hp", None),
                max_hp=getattr(members_by_id.get(combatant.id), "max_hp", None),
                armor_class=getattr(members_by_id.get(combatant.id), "armor_class", None),
            )
            for combatant in combat.combatants
        ),
        turn_order=combat.turn_order,
        active_combatant_id=combat.active_combatant_id,
        round_number=combat.round_number,
        round_seconds=combat_rules.ROUND_SECONDS,
        log=combat.log,
    )


def map_view(world_map: WorldMap) -> MapView:
    return MapView(
        id=world_map.id,
        cell_size_feet=world_map.cell_size_feet,
        cells=tuple(
            MapCellView(
                id=cell.id,
                x=cell.x,
                y=cell.y,
                boundaries={
                    direction: boundary.kind
                    for direction, boundary in cell.boundaries.items()
                },
                objects=tuple(
                    MapObjectView(obj.id, obj.model, obj.x, obj.y) for obj in cell.objects
                ),
            )
            for cell in world_map.cells
        ),
        signposts=tuple(
            SignpostView(sign.id, sign.label, sign.position, sign.offset, sign.heading)
            for sign in signposts.signposts_for(world_map)
        ),
    )
