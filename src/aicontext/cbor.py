"""Small strict deterministic-CBOR subset used by the experimental core.

Supports integers, byte/text strings, arrays, maps, booleans, and null. Floats, tags,
indefinite-length values, and unsupported simple values are deliberately rejected.
"""

from __future__ import annotations

from typing import Any


class CBORError(ValueError):
    """Invalid or unsupported CBOR data."""


def _head(major: int, value: int) -> bytes:
    if value < 0:
        raise CBORError("CBOR length/value cannot be negative")
    prefix = major << 5
    if value < 24:
        return bytes((prefix | value,))
    if value <= 0xFF:
        return bytes((prefix | 24, value))
    if value <= 0xFFFF:
        return bytes((prefix | 25,)) + value.to_bytes(2, "big")
    if value <= 0xFFFFFFFF:
        return bytes((prefix | 26,)) + value.to_bytes(4, "big")
    if value <= 0xFFFFFFFFFFFFFFFF:
        return bytes((prefix | 27,)) + value.to_bytes(8, "big")
    raise CBORError("integer exceeds uint64")


def dumps(value: Any) -> bytes:
    """Encode a value with preferred serialization and deterministic map ordering."""
    if value is None:
        return b"\xf6"
    if value is False:
        return b"\xf4"
    if value is True:
        return b"\xf5"
    if isinstance(value, int):
        return _head(0, value) if value >= 0 else _head(1, -1 - value)
    if isinstance(value, bytes):
        return _head(2, len(value)) + value
    if isinstance(value, str):
        try:
            encoded = value.encode("utf-8", errors="strict")
        except UnicodeEncodeError as exc:
            raise CBORError("text contains invalid Unicode scalar value") from exc
        return _head(3, len(encoded)) + encoded
    if isinstance(value, (list, tuple)):
        return _head(4, len(value)) + b"".join(dumps(item) for item in value)
    if isinstance(value, dict):
        pairs = [(dumps(key), dumps(item)) for key, item in value.items()]
        pairs.sort(key=lambda pair: pair[0])
        if len({key for key, _ in pairs}) != len(pairs):
            raise CBORError("map has duplicate encoded keys")
        return _head(5, len(pairs)) + b"".join(key + item for key, item in pairs)
    raise CBORError(f"unsupported CBOR value type: {type(value).__name__}")


class _Decoder:
    def __init__(self, data: bytes, *, max_depth: int, max_items: int) -> None:
        self.data = data
        self.offset = 0
        self.max_depth = max_depth
        self.remaining_items = max_items

    def take(self, count: int) -> bytes:
        if count < 0 or count > len(self.data) - self.offset:
            raise CBORError("truncated CBOR item")
        value = self.data[self.offset : self.offset + count]
        self.offset += count
        return value

    def argument(self, additional: int) -> int:
        if additional < 24:
            return additional
        sizes = {24: 1, 25: 2, 26: 4, 27: 8}
        if additional not in sizes:
            raise CBORError("indefinite or reserved additional information is unsupported")
        size = sizes[additional]
        value = int.from_bytes(self.take(size), "big")
        minimum = {1: 24, 2: 0x100, 4: 0x10000, 8: 0x100000000}[size]
        if value < minimum:
            raise CBORError("non-preferred integer/length encoding")
        return value

    def item(self, depth: int = 0) -> Any:
        if depth > self.max_depth:
            raise CBORError("maximum nesting depth exceeded")
        self.remaining_items -= 1
        if self.remaining_items < 0:
            raise CBORError("maximum item count exceeded")
        initial = self.take(1)[0]
        major, additional = initial >> 5, initial & 31
        if major in (0, 1):
            argument = self.argument(additional)
            return argument if major == 0 else -1 - argument
        if major in (2, 3):
            length = self.argument(additional)
            raw = self.take(length)
            if major == 2:
                return raw
            try:
                return raw.decode("utf-8", errors="strict")
            except UnicodeDecodeError as exc:
                raise CBORError("invalid UTF-8 text string") from exc
        if major == 4:
            length = self.argument(additional)
            if length > self.remaining_items:
                raise CBORError("array length exceeds item limit")
            return [self.item(depth + 1) for _ in range(length)]
        if major == 5:
            length = self.argument(additional)
            if length * 2 > self.remaining_items:
                raise CBORError("map length exceeds item limit")
            result: dict[Any, Any] = {}
            previous_key_encoding: bytes | None = None
            for _ in range(length):
                key_start = self.offset
                key = self.item(depth + 1)
                key_encoding = self.data[key_start : self.offset]
                if previous_key_encoding is not None and key_encoding <= previous_key_encoding:
                    raise CBORError("map keys are duplicated or not deterministically ordered")
                previous_key_encoding = key_encoding
                try:
                    if key in result:
                        raise CBORError("duplicate map key")
                    result[key] = self.item(depth + 1)
                except TypeError as exc:
                    raise CBORError("map key is not hashable in this implementation") from exc
            return result
        if major == 7 and additional in (20, 21, 22):
            return {20: False, 21: True, 22: None}[additional]
        raise CBORError("unsupported CBOR major type or simple value")


def loads(data: bytes, *, max_depth: int = 64, max_items: int = 1_000_000) -> Any:
    """Decode exactly one deterministic item with resource limits."""
    decoder = _Decoder(data, max_depth=max_depth, max_items=max_items)
    value = decoder.item()
    if decoder.offset != len(data):
        raise CBORError("trailing bytes after CBOR item")
    return value
