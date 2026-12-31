"""Strict JSON encoding for the dataclasses that cross the client/server boundary.

Decoding checks every field against its annotation, so code that receives a
decoded message can rely on its shape. Supported field types are `bool`, `int`,
`float`, `str`, `Literal`, `StrEnum`, `X | None`, `int | float`, tuples,
`dict[str, X]`, and nested dataclasses.
"""

from dataclasses import fields, is_dataclass
from enum import Enum
from functools import cache
import json
import math
import types
from typing import Literal, Union, get_args, get_origin, get_type_hints


MAX_MESSAGE_LENGTH = 1_000_000
MAX_STRING_LENGTH = 10_000


class ProtocolError(ValueError):
    """A message is malformed or does not match its declared shape."""


@cache
def _fields(cls) -> tuple[tuple[str, object], ...]:
    hints = get_type_hints(cls)
    return tuple((field.name, hints[field.name]) for field in fields(cls))


def to_data(value):
    """Convert a message into JSON-compatible values."""
    if is_dataclass(value) and not isinstance(value, type):
        return {name: to_data(getattr(value, name)) for name, _ in _fields(type(value))}
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (tuple, list)):
        return [to_data(item) for item in value]
    if isinstance(value, dict):
        return {key: to_data(item) for key, item in value.items()}
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    raise ProtocolError(f"cannot encode {type(value).__name__}")


def from_data[T](cls: type[T], data, path: str = "message") -> T:
    """Build a value of type `cls`, rejecting anything that does not fit."""
    return _decode(cls, data, path)


def _fail(path, expected):
    raise ProtocolError(f"{path} must be {expected}")


def _decode(hint, data, path):
    if hint is type(None):
        if data is not None:
            _fail(path, "null")
        return None
    if hint is bool:
        if type(data) is not bool:
            _fail(path, "a boolean")
        return data
    if hint is int:
        if type(data) is not int:
            _fail(path, "an integer")
        return data
    if hint is float:
        if type(data) not in (int, float) or (
            type(data) is float and not math.isfinite(data)
        ):
            _fail(path, "a finite number")
        return data
    if hint is str:
        if type(data) is not str or len(data) > MAX_STRING_LENGTH:
            _fail(path, f"a string of at most {MAX_STRING_LENGTH} characters")
        return data

    origin = get_origin(hint)
    args = get_args(hint)
    if origin in (Union, types.UnionType):
        for option in args:
            try:
                return _decode(option, data, path)
            except ProtocolError:
                continue
        _fail(path, f"{hint}")
    if origin is Literal:
        if not any(type(data) is type(option) and data == option for option in args):
            _fail(path, f"one of {list(args)}")
        return data
    if origin is tuple:
        if type(data) is not list:
            _fail(path, "a list")
        if len(args) == 2 and args[1] is Ellipsis:
            return tuple(
                _decode(args[0], item, f"{path}[{index}]")
                for index, item in enumerate(data)
            )
        if len(data) != len(args):
            _fail(path, f"a list of {len(args)} items")
        return tuple(
            _decode(arg, item, f"{path}[{index}]")
            for index, (arg, item) in enumerate(zip(args, data))
        )
    if origin is dict:
        if type(data) is not dict:
            _fail(path, "an object")
        return {
            _decode(args[0], key, f"{path} key"): _decode(
                args[1], item, f"{path}.{key}"
            )
            for key, item in data.items()
        }
    if isinstance(hint, type) and issubclass(hint, Enum):
        try:
            return hint(data)
        except ValueError:
            _fail(path, f"a valid {hint.__name__}")
    if is_dataclass(hint):
        if type(data) is not dict:
            _fail(path, "an object")
        declared = _fields(hint)
        if set(data) != {name for name, _ in declared}:
            _fail(path, f"an object with fields {[name for name, _ in declared]}")
        return hint(
            **{
                name: _decode(kind, data[name], f"{path}.{name}")
                for name, kind in declared
            }
        )
    raise TypeError(f"unsupported protocol type at {path}: {hint}")


def dumps(data) -> str:
    return json.dumps(data, allow_nan=False, separators=(",", ":"))


def loads(text):
    if type(text) is not str or len(text) > MAX_MESSAGE_LENGTH:
        raise ProtocolError("message must be text within the size limit")
    try:
        return json.loads(text)
    except (ValueError, RecursionError) as error:
        raise ProtocolError("message is not valid JSON") from error
