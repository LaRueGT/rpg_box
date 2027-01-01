"""Read and write Standard MIDI Files used by the synth music and SFX cues."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import struct


DEFAULT_PPQ = 480
DEFAULT_TEMPO = 500_000  # microseconds per quarter note (120 BPM)


@dataclass(frozen=True)
class MidiEvent:
    """A timed MIDI message. `tick` is in the file's pulses-per-quarter."""

    tick: int
    kind: str
    channel: int = 0
    note: int = 0
    velocity: int = 0
    program: int = 0
    tempo: int = DEFAULT_TEMPO


@dataclass(frozen=True)
class MidiFile:
    ppq: int
    events: tuple[MidiEvent, ...]

    @property
    def tempo(self) -> int:
        for event in self.events:
            if event.kind == "tempo":
                return event.tempo
        return DEFAULT_TEMPO


def write_midi(path, tracks, ppq=DEFAULT_PPQ, tempo=DEFAULT_TEMPO):
    """Write a format-1 MIDI file.

    `tracks` is a sequence of note lists. Each note is
    `(tick, channel, note, velocity, duration)`.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded_tracks = [_tempo_track(tempo)]
    for notes in tracks:
        encoded_tracks.append(_note_track(notes))
    header = b"MThd" + struct.pack(">IHHH", 6, 1, len(encoded_tracks), ppq)
    path.write_bytes(header + b"".join(encoded_tracks))
    return path


def read_midi(path) -> MidiFile:
    data = Path(path).read_bytes()
    if data[:4] != b"MThd":
        raise ValueError(f"{path} is not a MIDI file")
    header_length, fmt, track_count, ppq = struct.unpack(">IHHH", data[4:14])
    if fmt not in (0, 1):
        raise ValueError(f"{path} uses unsupported MIDI format {fmt}")
    offset = 8 + header_length
    events = []
    for _ in range(track_count):
        if data[offset : offset + 4] != b"MTrk":
            raise ValueError(f"{path} is missing a MIDI track")
        length = struct.unpack(">I", data[offset + 4 : offset + 8])[0]
        start = offset + 8
        events.extend(_read_track(data[start : start + length]))
        offset = start + length
    events.sort(key=lambda event: (event.tick, 0 if event.kind == "tempo" else 1))
    return MidiFile(ppq=ppq, events=tuple(events))


def ticks_to_seconds(tick, ppq, tempo):
    return (tick / ppq) * (tempo / 1_000_000)


def _tempo_track(tempo):
    payload = bytes([0x00, 0xFF, 0x51, 0x03]) + int(tempo).to_bytes(3, "big")
    payload += bytes([0x00, 0xFF, 0x2F, 0x00])
    return b"MTrk" + struct.pack(">I", len(payload)) + payload


def _note_track(notes):
    timed = []
    for tick, channel, note, velocity, duration in notes:
        channel = int(channel) & 0x0F
        timed.append((int(tick), 1, bytes([0x90 | channel, int(note), int(velocity)])))
        timed.append(
            (
                int(tick) + max(1, int(duration)),
                0,
                bytes([0x80 | channel, int(note), 0]),
            )
        )
    timed.sort()
    payload = bytearray()
    cursor = 0
    for tick, _order, message in timed:
        payload += _vlq(tick - cursor)
        payload += message
        cursor = tick
    payload += _vlq(0) + bytes([0xFF, 0x2F, 0x00])
    return b"MTrk" + struct.pack(">I", len(payload)) + payload


def _read_track(data):
    events = []
    tick = 0
    index = 0
    running = None
    while index < len(data):
        delta, index = _read_vlq(data, index)
        tick += delta
        status = data[index]
        if status < 0x80:
            if running is None:
                raise ValueError("MIDI running status used before a status byte")
            status = running
        else:
            index += 1
            if status < 0xF0:
                running = status
        if status == 0xFF:
            meta = data[index]
            index += 1
            length, index = _read_vlq(data, index)
            payload = data[index : index + length]
            index += length
            if meta == 0x51 and length == 3:
                events.append(
                    MidiEvent(tick=tick, kind="tempo", tempo=int.from_bytes(payload, "big"))
                )
            if meta == 0x2F:
                break
            continue
        if status in (0xF0, 0xF7):
            length, index = _read_vlq(data, index)
            index += length
            continue
        command = status & 0xF0
        channel = (status & 0x0F) + 1
        if command in (0xC0, 0xD0):
            value = data[index]
            index += 1
            if command == 0xC0:
                events.append(
                    MidiEvent(tick=tick, kind="program", channel=channel, program=value)
                )
            continue
        first = data[index]
        second = data[index + 1]
        index += 2
        if command == 0x90:
            kind = "note_off" if second == 0 else "note_on"
            events.append(
                MidiEvent(
                    tick=tick,
                    kind=kind,
                    channel=channel,
                    note=first,
                    velocity=second,
                )
            )
        elif command == 0x80:
            events.append(
                MidiEvent(
                    tick=tick,
                    kind="note_off",
                    channel=channel,
                    note=first,
                    velocity=second,
                )
            )
    return events


def _vlq(value):
    value = max(0, int(value))
    bytes_out = [value & 0x7F]
    value >>= 7
    while value:
        bytes_out.append(0x80 | (value & 0x7F))
        value >>= 7
    return bytes(reversed(bytes_out))


def _read_vlq(data, index):
    value = 0
    while True:
        byte = data[index]
        index += 1
        value = (value << 7) | (byte & 0x7F)
        if byte < 0x80:
            return value, index
