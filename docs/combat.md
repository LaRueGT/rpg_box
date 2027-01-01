# Combat test view

`Test Combat` from exploration or Test Pages opens a tactical view of the
first room. The authored guard encounter does not start this fight. Movement,
attacks, damage, victory, and defeat are not implemented yet. See
`planning.md` for the combat rules roadmap.

## Server state

`src/model/combat.py` holds `CombatState` on `GameSession`. Opening the view
sends `GetCombatView`. If no fight is active, the server places the party
and one Test Guard with `src/rules/combat_spawning.py`, then rolls
initiative in `src/rules/combat_rules.py`.

Each combatant rolls 1d6. Highest roll acts first. Ties reroll among the
tied combatants until the order is unique. Dexterity initiative modifiers
from `ability_rules.py` are not applied yet. An empty party still gets a
placeholder figure.

`CompleteCombatTurn` ends the active combatant's turn. After the last turn,
the next 10-second round begins and initiative is rolled again. Those 10
seconds are recorded on the combat view; they do not advance the adventure
clock. `EndCombat` clears the session's combat state. Leaving the test view
sends that request.

The client receives a `CombatView` with the map, combatants, squares, turn
order, active combatant, round number, and log. See `docs/client_server.md`.

## Presentation

`CombatPage` renders the server view with an orthographic top-down camera
and an oblique projection. The camera centers on the active combatant and
draws a turn box on that square. The side panel shows the active combatant's
name, AC, and HP. Test mode also shows the shared debug panel, an **Act**
button that completes the current turn, and **End Combat**. **Done** returns
to exploration or Test Pages. **Act** currently advances the turn and plays
the `hit` synth cue; it does not resolve an attack.

Entering the view plays the `combat_start` jingle. Leaving stops synth
music. See `docs/audio.md`.
