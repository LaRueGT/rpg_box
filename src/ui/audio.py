"""Trigger synth music and mixed WAV/synth sound effects from game events."""

from pathlib import Path
import time

from direct.task import Task
from panda3d.core import ConfigVariableString, Filename

from tools.sounds.amy_engine import (
    all_notes_off,
    load_cues,
    load_presets,
    mode,
    play_note,
    setup_cue_synths,
    start_live,
    stop,
)
from tools.sounds.generate_synth import generate_synth
from tools.sounds.midi_io import read_midi, ticks_to_seconds


ASSETS_DIR = Path(__file__).resolve().parents[2] / "assets"


class GameAudio:
    """Own AMY playback, WAV fallbacks, and encounter/combat cue selection."""

    def __init__(self, base, loader):
        self.base_window = base
        self.loader = loader
        self.assets_dir = ASSETS_DIR
        self.presets = load_presets(self.assets_dir / "synpresets")
        catalog = load_cues(self.assets_dir / "music")
        self.cues = catalog.get("cues", {})
        self.encounter_cues = catalog.get("encounter_cues", {})
        self.live = False
        self.music_sounds = {}
        self.sfx_sounds = {}
        self._music_name = None
        self._music_wav = None
        self._music_events = []
        self._music_index = 0
        self._music_started = 0.0
        self._music_loop = False
        self._music_then = None
        self._sfx_players = []
        self._task_name = "game-audio-synth"
        generate_synth(self.assets_dir, missing_only=True)
        self.reload_wavs()
        if _live_audio_allowed():
            self.live = start_live()
        if self.live:
            self.base_window.taskMgr.add(self._tick, self._task_name)

    def reload_wavs(self):
        music_dir = self.assets_dir / "music"
        sfx_dir = self.assets_dir / "sfx"
        self.music_sounds = _load_wavs(self.loader, music_dir.glob("*.wav"))
        self.sfx_sounds = _load_wavs(self.loader, sfx_dir.glob("synth_*.wav"))

    def play_cue(self, name):
        cue = self.cues.get(name)
        if cue is None:
            return
        if cue.get("kind") == "sfx":
            self._play_sfx(name, cue)
            return
        self._play_music(name, cue)

    def play_encounter(self, subtype):
        cue_name = self.encounter_cues.get(subtype)
        if cue_name:
            self.play_cue(cue_name)

    def play_combat_start(self):
        self.play_cue("combat_start")

    def play_camp(self):
        self.play_cue("camp")

    def stop_music(self):
        self._stop_music_wav()
        self._music_name = None
        self._music_events = []
        self._music_then = None
        self._music_loop = False
        if self.live and mode() == "live":
            all_notes_off()

    def shutdown(self):
        self.stop_music()
        if self.base_window.taskMgr.hasTaskNamed(self._task_name):
            self.base_window.taskMgr.remove(self._task_name)
        if self.live:
            stop()
            self.live = False

    def _play_music(self, name, cue):
        self.stop_music()
        self._music_name = name
        self._music_loop = bool(cue.get("loop"))
        self._music_then = cue.get("then")
        if self.live and mode() == "live":
            midi_path = self.assets_dir / "music" / cue["midi"]
            if midi_path.exists() and self.presets:
                setup_cue_synths(cue, self.presets, reset=True)
                midi = read_midi(midi_path)
                self._music_events = _timed_events(midi)
                self._music_index = 0
                self._music_started = time.monotonic()
                return
        sound = self.music_sounds.get(name)
        if sound is not None:
            sound.setLoop(self._music_loop)
            sound.play()
            self._music_wav = sound

    def _play_sfx(self, name, cue):
        if self.live and mode() == "live":
            midi_path = self.assets_dir / "music" / cue["midi"]
            if midi_path.exists() and self.presets:
                setup_cue_synths(cue, self.presets, reset=False)
                midi = read_midi(midi_path)
                player = {
                    "events": _timed_events(midi),
                    "index": 0,
                    "started": time.monotonic(),
                }
                self._sfx_players.append(player)
                return
        sound = self.sfx_sounds.get(name)
        if sound is not None:
            sound.play()

    def _tick(self, task):
        now = time.monotonic()
        self._advance_music(now)
        remaining = []
        for player in self._sfx_players:
            if not self._advance_player(player, now):
                remaining.append(player)
        self._sfx_players = remaining
        return Task.cont

    def _advance_music(self, now):
        if not self._music_events:
            if self._music_wav is not None and not self._music_loop:
                # WAV fallback has no end callback here; chained loops use live MIDI.
                return
            return
        finished = self._advance_player(
            {
                "events": self._music_events,
                "index": self._music_index,
                "started": self._music_started,
            },
            now,
            store_index=True,
        )
        if not finished:
            return
        if self._music_loop:
            setup_name = self._music_name
            cue = self.cues.get(setup_name)
            if cue is not None:
                setup_cue_synths(cue, self.presets, reset=False)
            self._music_index = 0
            self._music_started = now
            return
        then = self._music_then
        self._music_events = []
        if then:
            self.play_cue(then)

    def _advance_player(self, player, now, store_index=False):
        events = player["events"]
        index = self._music_index if store_index else player["index"]
        elapsed = now - (self._music_started if store_index else player["started"])
        while index < len(events) and events[index][0] <= elapsed:
            _time, channel, note, velocity = events[index]
            play_note(channel, note, velocity)
            index += 1
        if store_index:
            self._music_index = index
        else:
            player["index"] = index
        if index < len(events):
            return False
        tail = 0.35
        end_time = events[-1][0] + tail if events else 0
        return elapsed >= end_time

    def _stop_music_wav(self):
        if self._music_wav is not None:
            self._music_wav.stop()
            self._music_wav = None


def _live_audio_allowed():
    library = ConfigVariableString("audio-library-name", "").getValue()
    return library != "null"


def _load_wavs(loader, paths):
    sounds = {}
    for path in sorted(paths):
        name = path.stem.removeprefix("synth_")
        sounds[name] = loader.loadSfx(str(Filename.fromOsSpecific(str(path))))
    return sounds


def _timed_events(midi):
    events = []
    for event in midi.events:
        if event.kind not in {"note_on", "note_off"}:
            continue
        velocity = event.velocity / 127 if event.kind == "note_on" else 0
        events.append(
            (
                ticks_to_seconds(event.tick, midi.ppq, midi.tempo),
                event.channel,
                event.note,
                velocity,
            )
        )
    return events
