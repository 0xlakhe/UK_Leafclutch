import os
import time
import uuid


def uuid7() -> uuid.UUID:
    """Return an application-generated RFC 9562 UUIDv7 without a DB extension."""

    milliseconds = int(time.time_ns() // 1_000_000) & ((1 << 48) - 1)
    random_bits = int.from_bytes(os.urandom(10), "big")
    value = (milliseconds << 80) | (0x7 << 76) | (random_bits & ((1 << 76) - 1))
    value = (value & ~(0b11 << 62)) | (0b10 << 62)
    return uuid.UUID(int=value)
