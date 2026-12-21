"""Bounded text framing and reader error reporting."""

from collections.abc import Iterator
from queue import Queue
from typing import TextIO


def bounded_lines(stream: TextIO, limit: int) -> Iterator[tuple[str, bool]]:
    """Yield a bounded prefix and whether a logical line was truncated."""
    while True:
        line = stream.readline(limit + 1)
        if not line:
            return
        truncated = len(line.rstrip("\n")) > limit
        if truncated and not line.endswith("\n"):
            while True:
                tail = stream.readline(limit + 1)
                if not tail or tail.endswith("\n"):
                    break
        yield line[:limit], truncated


def read_reporting_errors(target, stream, errors: Queue, *args, **kwargs):
    """Report both reader and stream closure failures to the caller."""
    try:
        try:
            target(stream, *args, **kwargs)
        finally:
            stream.close()
    except Exception as error:
        errors.put(error)
