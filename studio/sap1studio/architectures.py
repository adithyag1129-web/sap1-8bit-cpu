"""Runs one program on the RTL of every version, so they can be compared side by side."""
from __future__ import annotations

from . import pipeline
from .ppa import VERSIONS, measure

LIMIT = 10_000               # clock cycles


class Unsupported(ValueError):
    """The versions cannot be compared on this program."""


def compare(image: list[int]) -> list[dict]:
    """Cycles, instructions and OUT values of a program on each version, from Verilator."""
    if pipeline.runs_what_it_stored(image, LIMIT):
        raise Unsupported("This program runs bytes it stored itself. The pipeline has a "
                          "separate program memory, so it cannot run it.")
    rows = []
    for name, (title, change, memories) in VERSIONS.items():
        result = measure(name, image, LIMIT)
        if result is None:
            raise Unsupported(f"This program did not reach HLT within {LIMIT:,} clock cycles "
                              f"on: {title}.")
        cycles, instructions, outputs = result
        rows.append({"id": name, "title": title, "change": change, "memories": memories,
                     "cycles": cycles, "instructions": instructions,
                     "cpi": round(cycles / instructions, 2), "outputs": outputs})
    return rows
