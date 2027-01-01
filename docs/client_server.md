# Client/server architecture

The game runs as one program, but it is split into a client that shows the
game and a server that owns it. The player operates the UI, the UI sends a
request, and the server validates it, applies the rules, and replies with the
new state.

## Layout

| Side | Code | Responsibility |
| --- | --- | --- |
| Shared | `src/protocol/` | Requests, responses, views, JSON encoding, and the `Connection` interface |
| Server | `src/server/`, `src/rules/`, `src/model/` | Game state, validation, rules, dice, and content |
| Client | `src/client/`, `src/ui/`, `src/*_fsm.py` | Input, rendering, screen changes, and the latest received state |
| Wiring | `src/local_game.py` | Creates the in-process server and a session that signs in to it |

`tests/test_architecture.py` fails when client code imports server, rules, or
model code, or when server code imports the client. The only module that
joins both sides is `src/local_game.py`.

## Connecting and signing in

The intro and cover run without a connection. Pressing Play on the cover calls
`UiFsm.cover_play()`, which signs in and then opens the main menu. Test mode
skips the cover, so `MasterFSM` signs in at startup instead. Quitting from the
main menu signs out.

1. `ClientSession` (`src/client/session.py`) sends a `Hello` holding the
   protocol version and `Credentials` (`src/protocol/auth.py`).
2. `GameServer.open()` checks the version and asks its `Authenticator`
   (`src/server/auth.py`) for an `Account`.
3. The server answers with a `Welcome` and, only on success, a connection
   bound to that account.

`LocalAuthenticator` admits the local player silently, so the player sees
nothing. If sign-in fails, the cover shows the reason and Play tries again.

To add real accounts, give `ClientSession` a callable that supplies
credentials (for example from a login screen) and pass `GameServer` an
`Authenticator` that verifies them. `GameServer.connect()` skips the handshake
and is meant only for trusted in-process callers and tests.

## One move

1. The player presses `W` and `ExplorationPage` calls `client.send(MoveForward())`.
2. `GameClient` encodes the request as JSON and passes it to its connection.
3. `GameServer` decodes it strictly, checks that the party is exploring, and
   calls `adventure.move_forward()`.
4. The response says whether the move was accepted and carries the new
   `AdventureState`: position, facing, time, party, scene text, search targets,
   and any encounter.
5. `GameClient` stores that state, and the page moves the camera to it.

## Adding a player action

1. Put the game logic in `src/rules/`.
2. Add a request in `src/protocol/requests.py`. Describe intent, such as
   "search the chest", and identify things by ID. Never accept results, prices,
   rolls, or coordinates the server can work out itself.
3. Add a handler in `src/server/handlers.py` (or
   one of the `*_handlers.py` modules beside it) that names the phases where the
   request is allowed and rejects anything invalid before changing state.
4. If the UI needs new information, add it to a view in
   `src/protocol/views.py` and fill it in `src/server/views.py`. Leave out
   anything the player should not know yet.
5. Send the request from the UI with `client.send(...)` and render from
   `client.state`.

## Phases

`src/rules/adventure_flow.py` derives the phase from `GameSession`: `scene`,
`exploration`, `camp`, `encounter`, `drama_roll`, or `distribution`. The server
rejects requests made in the wrong phase. `adventure_state()` in
`src/adventure_fsm.py` maps each phase to a screen. `adventure_flow.resume()`
is the one place that decides what happens when the adventure continues.

## Inventory, treasure, and shops

`src/rules/inventory_rules.py` holds the item actions and decides what can be
managed. While treasure or a shop is pending, that is the party and the items
on offer. Otherwise it is the party, or the whole roster when no party is
assigned, and the menu's item screen can be used in any phase.

Requests name characters and items by ID. The server looks IDs up only among
the characters in play, the named character's own items, and the items
currently offered. Item views carry a name and location; prices are sent only
for shop stock, and an item's value is revealed by appraisal.

`GameServer(test_shop=True)` enables the unlimited free test shop.
`src/local_game.py` turns it on for local play; it is off by default.

## Encounters and presentation cues

An encounter view carries `id`, `name`, `text`, optional drama-roll fields,
and `subtype`. The client uses `subtype` only for presentation, such as
choosing a synth music cue. Hidden discoveries and unrevealed encounters stay
on the server. See `docs/encounters.md` and `docs/audio.md`.

## Combat test view

`GetCombatView` starts a fight if none is active, then returns the current
map, party, combatants, initiative order, round number, and log. Placement
comes from `src/rules/combat_spawning.py`. An empty party still receives one
placeholder figure and a Test Guard opponent. `CompleteCombatTurn` finishes
the active combatant's turn and, after the last turn, starts the next round
with a new initiative roll. `EndCombat` clears `session.combat`. The client
renders that view; it does not roll initiative or import combat rules. See
`docs/combat.md`.

## Test pages

`GameServer(test_pages=True)` accepts `PrepareTestPage` and
`RestoreTestSandbox`. The first request copies the roster and session,
fills sample characters when needed, and applies page-specific setup such
as entering the first room or preparing a creation draft. Restore puts
the original game back. `src/local_game.py` turns this on for local play.

## Roster, party, and character sheets

Every state includes a short summary of each roster character and the party
size limit. The assignment screen keeps its selection locally and submits it
with `AssignParty` when the player leaves. `src/rules/party_rules.py` enforces
the limit and refuses to delete party members. Full character sheets are
fetched on demand with `GetCharacterSheets`; the server computes their derived
values without changing the character.

## Character creation

The server holds one private `CharacterDraft` per connection
(`src/rules/character_creation.py`, `src/server/creation_handlers.py`). It
advances through `choose`, `adjust`, `roll_hp`, and `name`, and refuses steps
taken out of order. Each reply carries a `CreationView` listing the choices
currently allowed, which the page renders as given.

- Ability scores and hit points are each rolled once per draft. Cancelling and
  starting over gives a new roll.
- Racial modifiers keep scores within 3-18.
- Lowering Strength, Intelligence, or Wisdom by 2 (not below 9) earns one point
  to raise a prime requisite, up to 18. Points must be spent before continuing.
- Names are trimmed and limited to 40 printable characters.
- Only `FinishCreation` changes shared state and notifies other players.

## Multiple players

The server assigns each connection a player ID, so a request cannot claim to
come from someone else. When one player's request is accepted, the other
connections receive the new state, and `GameClient.subscribe()` passes it on.
All connections currently share one roster and party. Per-player ownership, networking,
and asynchronous calls are not implemented.

Screens talk to the game only through the client. The current screens,
including the combat test view and the test-page sandbox, have all moved onto
that boundary.
