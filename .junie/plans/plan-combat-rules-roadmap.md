---
sessionId: session-261228-113241-3izs
---

# Requirements

### Goal
Update `planning.md` and add focused code comments to prepare for combat rules without implementing or changing gameplay.

### Scope
- Refresh the combat UI status: standalone perspective view, five-foot material grid, boundary-aware panning, cutaway walls, sample tokens and temporary Done action. Keep its presentation-only and not-yet-authored-encounter limitations clear.
- Prioritize a staged OSE/B/X-inspired combat roadmap for initiative, turns, movement, armor and melee; use the user's specified rules where they differ from or refine a source.
- Describe morale, missile and spell phases for ordering and future integration, but defer their implementation. Preserve existing non-combat priorities and known exploration test failure without claiming a fresh full-suite result.
- Add concise, future-facing comments at relevant existing integration seams. Do not implement combat, alter runtime behavior, create new modules or rewrite unrelated documentation.

# Technical Design

### Roadmap content
Document ten-second rounds: declarations first, including spells and engaged combatants' withdrawal or retreat choices; then side initiative. The winning side proceeds through morale, movement, missile attacks, spellcasting and melee, followed by the other side in the same order. Spell declarations, disruption after damage or a failed save before casting, and the inability to move while casting are future-facing constraints; missile range, Dexterity and cover modifiers and morale triggers/2d6 outcomes are also recorded for later work.

Break future work into incremental milestones with dependencies and acceptance checks:
1. Dedicated tactical state and encounter lifecycle: combatants, sides, positions, round/phase, declarations and per-round resources; keep presentation separate and define persistence and outcome handoff.
2. Side initiative and phase advancement with deterministic dice tests, round reset and placeholders for deferred phases.
3. Five-foot movement using encounter speed (typically one third of exploration speed), map boundaries and occupancy; engaged combatants declare fighting withdrawal at half speed with a clear path, or retreat at full speed with immediate enemy attacks at +2 that ignore shield AC.
4. Equipment-aware descending AC and melee: existing THAC0, Strength attack/damage modifiers, weapon damage data, hit points and incapacitation; connect commands and feedback to the existing action bar and encounter flow.

Flag unresolved choices rather than presenting them as implemented rules: initiative dice, ties and modifiers; diagonal movement, adjacency and occupancy; opportunity-attack multiplicity; weapon damage source, attack-roll edge cases and zero-HP outcomes; enemy definitions and combat exit handling. Reconcile these against the chosen OSE source and the user's refinements before implementation.

### Integration points
- `GameSession` in `src/model/game_session.py` would hold the active dedicated combat state; `src/rules/encounters.py` and `src/master_fsm.py` would start and resolve it. `CombatPage` would render state and dispatch actions rather than own rules.
- Reuse `src/rules/combat_rules.py` for THAC0-related foundations, `ability_rules.py` for modifiers, `equipment_rules.py` for equipped armor/shield and `Character.damage_taken` for HP. `Item` and `weapons_table.csv` currently lack damage dice.
- Distinguish `Character.movement_rate`/`encumbrance_rules.py` exploration speed from encounter speed in `data/tables/movement_table.csv`. The world map uses ten-foot cells; future tactical positions must resolve five-foot subcells and honor `WorldMap.boundary_at`.
- Add brief comments only where they clarify these future handoffs, notably `GameSession`, combat page token/actions, encounter transition, combat/equipment rules, and movement/map boundaries; avoid speculative boilerplate or comments implying features already exist.

### Future data flow
```mermaid
graph LR
Encounter --> Session
Session --> CombatState
CombatPage --> CombatRules
CombatRules --> CombatState
CombatRules --> MapEquipment
CombatState --> CombatPage
```

# Validation

- Review `planning.md` for accurate current status, the complete user-specified round sequence, explicit deferred phases and actionable milestones.
- Check each new comment against the roadmap and confirm changes are documentation/comments only, preserving existing working-tree changes.
- Run `git diff --check` and focused combat/encounter tests if practical; report the known exploration graphics-window-count failure separately if encountered. Do not claim new runtime functionality.

# Delivery Steps

### ✓ Step 1: Refresh the current combat status and priorities
The development plan accurately reflects the current combat prototype and its next priority.

- Update stale camera, grid, panning and layout descriptions in `planning.md`.
- Move combat planning into the recommended order while retaining relevant playtest and non-combat work.
- Preserve the known test-baseline caveat without implying a new full-suite run.

### ✓ Step 2: Document the combat rules roadmap
`planning.md` describes a staged path from the current prototype to the requested combat rules.

- Record the specified declaration, side-initiative and phase sequence, including future morale, missile and spell requirements.
- Define milestones for dedicated combat state, initiative/turns, tactical movement, armor and melee integration.
- Identify dependencies, verification scenarios and unresolved OSE interpretation and data decisions.

### ✓ Step 3: Annotate future combat integration seams
Existing code points to the relevant roadmap without changing gameplay.

- Add concise comments to the appropriate session, encounter, combat page, rules and movement/map seams identified during implementation.
- Keep comments accurate about what is not implemented and avoid unrelated changes.
- Review the diff, run `git diff --check`, and run focused combat and encounter tests if practical.