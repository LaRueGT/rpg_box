# AMY synthesizer

The game uses [AMY](https://github.com/shorepine/amy), a C synthesizer with
Python bindings, for short dungeon-synth music and a few synth effects. Install it
through this project's `uv` environment. Do not `pip install amy` from PyPI;
that name belongs to an unrelated package. `pyproject.toml` already points
`amy` at the shorepine GitHub repository.

AMY is strongest here as an FM instrument. Most pitched parts use its built-in
DX7-style patches. Choir, drone, and skin drums use custom FM user patches.
The intended sound is dungeon synth: pipes, organ, harpsichord, recorder,
flute, harp, strings, choir, bells, chimes, and sparse drums, tuned toward
modal fantasy rather than a bright orchestral brass section.

`docs/audio.md` lists when those cues play. This page is the authoring and
runtime guide.

## Layout

| Path | Role |
| --- | --- |
| `assets/synpresets/*.json` | Named instrument patches |
| `assets/music/*.mid` | Cue scores |
| `assets/music/cues.json` | Cue catalog: MIDI file, kind, loop flag, and channel-to-preset map |
| `src/tools/sounds/amy_engine.py` | Start AMY, load presets, render MIDI offline |
| `src/tools/sounds/midi_io.py` | Read and write Standard MIDI Files |
| `src/tools/sounds/generate_synth.py` | Write the authored scores and render WAV fallbacks |
| `src/ui/audio.py` | Live playback, WAV fallback, and game-event triggers |

The server never imports AMY. Encounter screens choose music from the
`subtype` field on `EncounterView`.

## Instrument presets

A preset is a JSON object with an `id` matching its filename. Built-in AMY
patches use `patch`, `num_voices`, and `synth_level`:

```json
{
  "id": "flute",
  "name": "Flute",
  "patch": 151,
  "num_voices": 4,
  "synth_level": 1.25
}
```

AMY patch numbers 0–127 are Juno analog presets, 128–255 are DX7 FM presets,
256 is piano, and 384–390 are GM drum kits. The current ensemble uses:

| Preset | AMY patch | Instrument |
| --- | --- | --- |
| `flute` | 151 | DX7 FLUTE 1 |
| `recorder` | 208 | DX7 RECORDER |
| `pipes` | 145 | DX7 PIPES 1 |
| `organ` | 144 | DX7 E.ORGAN 1 |
| `harpsichord` | 146 | DX7 HARPSICH 1 |
| `harp` | 188 | DX7 HARP 1 |
| `strings` | 132 | DX7 STRINGS 2 |
| `bells` | 153 | DX7 TUB BELLS |
| `chimes` | 217 | DX7 CHIMES |
| `timpani` | 155 | DX7 TIMPANI |
| `choir` | user patch 1026 | Detuned FM choir pad |
| `drone` | user patch 1025 | Slow FM fifth drone |
| `skin_drum` | user patch 1024 | Custom FM drum |
| `war_drums` | 384 | GM kit; unused by current cues |

`war_drums` is kept as a preset, but the GM kit needs more oscillators per
voice than the current cues allocate. Martial drum parts use `skin_drum`
instead.

A custom patch omits `patch` and supplies `user_patch` plus AMY setup
commands. User patch numbers are 1024–1055. `skin_drum.json` is a plucked
example: two sine operators in DX7 algorithm 1, a fast modulator decay, and
a carrier pitch drop. `choir.json` and `drone.json` use slower attacks and,
for the choir, a slightly detuned second oscillator.

`synth_level` is the per-instrument volume. Raise it for quiet patches such
as the custom choir or drone rather than turning the whole mix up until other
parts clip.

## Cues and MIDI

`generate_synth.py` holds the current scores and writes format-1 MIDI files
at 480 pulses per quarter. Score helpers in that file use 1-based channels
and convert them to MIDI's 0-based channel bytes when writing. The cues are
short modal phrases: dungeon and combat sit in A aeolian or E phrygian, while
camp and shop use D dorian. Each cue in `cues.json` names that MIDI file, a
`kind` of `music` or `sfx`, whether it loops, and which preset each MIDI
channel uses. Channel numbers in the cue file and in playback are 1-based,
matching AMY synth numbers.

Music cues currently use channels 1–5 and 10. Synth effects use channels 11
and 12 so a hit can sound over a still-ringing jingle. Starting a music cue
resets AMY and loads that cue's parts. Starting an effect loads only the
effect parts and leaves the music synths alone.

Playback tracks which synths have been created and sends notes or note-offs
only to those synths. AMY prints `synth N not defined` if a command addresses
a voice that was never allocated.

`loop` and `then` are supported by the player. Current cues set `loop` to
false and do not chain into another cue. Combat used to continue into a
looping bed; that cue is gone.

## Runtime playback

`GuiRoot` creates `GameAudio` after loading the procedural WAVs. `GameAudio`
generates missing MIDI and fallback WAVs, then starts AMY live unless
`audio-library-name` is `null`. A Panda3D task walks the current MIDI events
against a monotonic clock and sends note-on and note-off messages to AMY.

If live AMY cannot start, music and synth effects play the stereo WAVs
rendered by `generate_synth.py`: `assets/music/<cue>.wav` for music and
`assets/sfx/synth_<cue>.wav` for effects.

AMY opens its own audio device. Panda3D continues to play the procedural
WAV effects through its mixer.

## Adding a cue

1. Add or reuse presets in `assets/synpresets/`.
2. Add a score to `SCORES` in `src/tools/sounds/generate_synth.py`, or drop a
   Standard MIDI File into `assets/music/`.
3. Add the cue to `assets/music/cues.json`, including the channel map.
4. Trigger it from the client with `ui.play_cue("name")`, or map an encounter
   subtype in `encounter_cues`.
5. Run the synth generator and listen to both the live MIDI path and the WAV
   fallback.

Keep music short. Prefer a one-shot sting or jingle over a looping bed unless
a later design specifically wants ambience. Keep server code free of AMY and
of file paths under `assets/music/`.

## Regenerating

```bash
PYTHONPATH=src uv run python src/tools/sounds/generate_synth.py
```

`missing_only=True` leaves existing MIDI and WAV files in place. A full run
rewrites the authored MIDI files and re-renders every cue WAV. Test Pages
**Regenerate Sounds** does that full run after deleting the existing synth
WAVs. Tests cover preset loading, MIDI round-trips, audible stereo renders,
and the rule that note-offs must not address synths that were never created.
