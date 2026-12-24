"""The protobuf wire format, read by hand: just enough of it for WaniKani subjects.

Why not generated bindings: this keeps the build on the standard library alone, so it pins
nothing but Python. The reader is small, and `python3 -m terrain check-decoder` compares it
against protobuf's own parser, driven by the fork's .proto, over every subject in the cache.
"""

VARINT, I64, LEN, I32 = 0, 1, 2, 5


class DecodeError(ValueError):
    pass


def read_varint(buf, pos):
    result = 0
    shift = 0
    while True:
        if pos >= len(buf):
            raise DecodeError("truncated varint")
        byte = buf[pos]
        pos += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result, pos
        shift += 7
        if shift >= 70:
            raise DecodeError("varint longer than ten bytes")


def fields(buf):
    """Yield (field_number, wire_type, value) for each field of one message, in wire order.

    VARINT values are unsigned integers; I64 and I32 values are their raw bytes; LEN values are
    the raw bytes of the string, message or packed run. Unknown fields are yielded like any
    other, so a caller skips a field by ignoring it.
    """
    pos = 0
    end = len(buf)
    while pos < end:
        key, pos = read_varint(buf, pos)
        number, wire_type = key >> 3, key & 7
        if number == 0:
            raise DecodeError("field number 0")
        if wire_type == VARINT:
            value, pos = read_varint(buf, pos)
        elif wire_type == I64:
            value, pos = buf[pos:pos + 8], pos + 8
        elif wire_type == LEN:
            length, pos = read_varint(buf, pos)
            value, pos = buf[pos:pos + length], pos + length
        elif wire_type == I32:
            value, pos = buf[pos:pos + 4], pos + 4
        else:
            raise DecodeError(f"wire type {wire_type} (groups are not supported)")
        if pos > end:
            raise DecodeError(f"field {number} runs past the end of the message")
        yield number, wire_type, value


def signed64(value):
    """An int64 or enum arrives as the unsigned varint of its two's complement."""
    return value - (1 << 64) if value >= (1 << 63) else value


def varints(number, wire_type, value):
    """The elements of a repeated integer field: packed (LEN) or one per field (VARINT).

    A parser must accept both forms whatever the .proto says, so this does.
    """
    if wire_type == VARINT:
        return [signed64(value)]
    if wire_type == LEN:
        out = []
        pos = 0
        while pos < len(value):
            element, pos = read_varint(value, pos)
            out.append(signed64(element))
        return out
    raise DecodeError(f"field {number}: wire type {wire_type} for a repeated integer")


def scalar(number, wire_type, value):
    """A singular integer, bool or enum field."""
    if wire_type != VARINT:
        raise DecodeError(f"field {number}: wire type {wire_type} for an integer")
    return signed64(value)


def text(number, wire_type, value):
    """A string field, which proto3 requires to be valid UTF-8."""
    if wire_type != LEN:
        raise DecodeError(f"field {number}: wire type {wire_type} for a string")
    try:
        return bytes(value).decode("utf-8")
    except UnicodeDecodeError as e:
        raise DecodeError(f"field {number}: not UTF-8") from e


def message(number, wire_type, value):
    """An embedded message field's bytes."""
    if wire_type != LEN:
        raise DecodeError(f"field {number}: wire type {wire_type} for a message")
    return value
