# Audio

The game mixes two playback paths:

- Procedural WAV effects in `assets/sfx/` for footsteps, button clicks, dice,
  and coins. `src/tools/sounds/generate_sounds.py` writes those files.
- AMY dungeon-synth music and a few synth effects. Instrument patches live in
  `assets/synpresets/`, MIDI cues live in `assets/music/`, and
  `src/tools/sounds/generate_synth.py` writes the MIDI files and renders WAV
  fallbacks.

`docs/synthesizer.md` describes the AMY patches, cue files, and authoring
workflow. This page covers what the player hears and where the client
triggers it.

AMY is the shorepine synthesizer from GitHub. The PyPI package named `amy`
is a different library. The client plays MIDI through AMY at runtime when
speakers are available. Tests that set `audio-library-name null` skip live
playback. If a cue is requested in that case, the client plays the rendered
WAV fallback instead.

## Procedural effects

Missing footstep, click, dice, and coin WAVs are generated at UI startup.
Successful cell movement plays a random footstep. Drama rolls play a dice
or coin sound. DirectGUI buttons use a default click sound. Art and sound
variation use `src/ui/variants.py` and never consume gameplay rolls; see
`docs/dice.md`.

## Synth music and effects

`src/ui/audio.py` owns cue selection and playback. The server does not play
sound. It does send encounter `subtype` on `EncounterView` so the client can
choose music without importing rules code.

| Moment | Cue |
| --- | --- |
| Combat test view opens | `combat_start` |
| Treasure encounter screen | `treasure` |
| Trap encounter screen | `danger` |
| Shop encounter screen | `shop` |
| Generic or character encounter screen | `encounter` |
| Camp screen | `camp` |
| Combat **Act** | `hit` |

Combat plays the opening jingle only. There is no looping combat bed.
Leaving combat stops any remaining synth notes. Camp and encounter jingles
are not stopped when those screens close; the next music cue replaces them.
Drama-roll tests play a dice or coin sound and do not start a synth music
cue. The `chest` cue is authored in `assets/music/cues.json` and is not
triggered by the current treasure flow.

## Regeneration

Missing synth MIDI and WAV fallbacks are generated at UI startup, the same
way missing procedural effects are. The Test Pages **Regenerate Sounds**
button rebuilds the procedural WAVs, rewrites the authored MIDI scores, and
re-renders the synth fallbacks, then reloads the UI sounds.

```bash
PYTHONPATH=src uv run python src/tools/sounds/generate_sounds.py
PYTHONPATH=src uv run python src/tools/sounds/generate_synth.py
```

Rendered synth WAVs are ignored by Git. The MIDI files, cue catalog, and
presets are tracked.
