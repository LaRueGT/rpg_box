"""Character creation requests, applied to the sender's private draft."""

from model.alignment import Alignment
from model.pcclass import PCClass
from model.race import Race
from protocol import requests
from protocol.views import (
    CreationAbility,
    CreationOption,
    CreationStage,
    CreationView,
    Outcome,
)
from rules import ability_rules, character_creation as creation
from rules.character_creation import CharacterDraft
from server.handlers import Rejected, Reply, handles


def creation_view(draft: CharacterDraft) -> CreationView:
    character = draft.character
    rolled = draft.rolled is not None
    choosing = draft.stage == creation.CHOOSE

    abilities = []
    for name in creation.ABILITY_NAMES:
        if not rolled:
            abilities.append(CreationAbility(name))
            continue
        score = draft.score(name)
        abilities.append(
            CreationAbility(
                name,
                (draft.rolled or {})[name],
                score,
                ability_rules.ability_modifier(score),
                draft.can_raise(name),
                draft.can_lower(name),
            )
        )

    classes = []
    for option in PCClass:
        factor = (
            creation.calculate_exp_factors(character, [option])[0]
            if draft.classes_open
            else None
        )
        classes.append(
            CreationOption(
                option.name,
                str(option),
                choosing and draft.class_selectable(option),
                option in character.char_classes,
                factor,
            )
        )

    confirmed = draft.stage in (creation.ROLL_HP, creation.NAME)
    can_continue = {
        creation.CHOOSE: draft.choices_complete,
        creation.ADJUST: draft.points == 0,
    }.get(draft.stage, True)
    return CreationView(
        stage=CreationStage(draft.stage),
        rolled=rolled,
        abilities=tuple(abilities),
        races=tuple(
            CreationOption(
                r.name,
                str(r),
                choosing and draft.race_allowed(r),
                r is character.char_race,
            )
            for r in Race
        ),
        alignments=tuple(
            CreationOption(
                a.name, str(a), choosing and rolled, a is character.char_alignment
            )
            for a in Alignment
        ),
        genders=tuple(
            CreationOption(g, g, choosing and rolled, g == character.gender)
            for g in creation.GENDERS
        ),
        classes=tuple(classes),
        models=tuple(
            CreationOption(m, m.title(), not choosing, m == character.model)
            for m in creation.MODELS
        ),
        can_continue=can_continue,
        points=draft.points,
        attack_values=tuple(sorted(character.attack_values.items()))
        if confirmed
        else (),
        max_hp=character.max_hp if draft.stage == creation.NAME else None,
    )


def _draft(game) -> CharacterDraft:
    if game.slot.draft is None:
        raise Rejected("No character is being created.")
    return game.slot.draft


def _apply(step):
    try:
        return step()
    except ValueError as error:
        raise Rejected(str(error)) from error


@handles(requests.StartCreation, read_only=True, uses_game=True)
def start_creation(game, request):
    game.slot.draft = CharacterDraft()
    return Reply(creation=creation_view(game.slot.draft))


@handles(requests.CancelCreation, read_only=True, uses_game=True)
def cancel_creation(game, request):
    game.slot.draft = None
    return Reply()


@handles(requests.FinishCreation, uses_game=True)
def finish_creation(game, request):
    draft = _draft(game)
    character = _apply(lambda: draft.finish(request.name))
    game.roster.append(character)
    game.slot.draft = None
    return Reply(outcome=Outcome(created_character_id=game.ids.id_for(character)))


# Steps that change only the sender's draft.
STEPS = {
    requests.GetCreation: lambda d, r: None,
    requests.RollAbilities: lambda d, r: d.roll_abilities(),
    requests.ChooseRace: lambda d, r: d.choose_race(r.race),
    requests.ChooseAlignment: lambda d, r: d.choose_alignment(r.alignment),
    requests.ChooseGender: lambda d, r: d.choose_gender(r.gender),
    requests.SetClass: lambda d, r: d.set_class(r.pc_class, r.selected),
    requests.ConfirmChoices: lambda d, r: d.confirm_choices(),
    requests.AdjustAbility: lambda d, r: d.adjust(r.ability, r.direction == "up"),
    requests.ResetAdjustments: lambda d, r: d.reset_adjustments(),
    requests.ConfirmAdjustments: lambda d, r: d.confirm_adjustments(),
    requests.RollHitPoints: lambda d, r: d.roll_hit_points(),
    requests.ChooseModel: lambda d, r: d.choose_model(r.model),
}


def _register(kind, step):
    def run(game, request):
        draft = _draft(game)
        _apply(lambda: step(draft, request))
        return Reply(creation=creation_view(draft))

    handles(kind, read_only=True, uses_game=True)(run)


for _kind, _step in STEPS.items():
    _register(_kind, _step)
