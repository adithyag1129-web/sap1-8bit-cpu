"""The versions of the CPU that share the baseline's instruction set and test harness.

Each one is a folder in rtl_variants whose files replace the baseline files of the same
name. Results must be identical; only the number of clock cycles may differ.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Variant:
    title: str
    change: str
    no_b: bool = False
    direct_fetch: bool = False

    def cycles(self, opcode: int) -> int:
        """Clock cycles the instruction set description gives this version."""
        base = {0x1: 4, 0x4: 4, 0x2: 5, 0x3: 5}.get(opcode, 3)
        return base - self.direct_fetch - (self.no_b and opcode in (0x2, 0x3))

    @property
    def states(self) -> tuple[str, ...]:
        """Control states this version has, by their baseline names."""
        unused = set()
        if self.direct_fetch:
            unused.add("FETCH2")
        if self.no_b:
            unused.add("EXEC3")
        return tuple(s for s in ("FETCH1", "FETCH2", "EXEC1", "EXEC2", "EXEC3", "HALT")
                     if s not in unused)


VARIANTS = {
    "baseline": Variant("Baseline", "The original SAP-1"),
    "no_b": Variant("No B register", "ADD and SUB use the RAM output directly", no_b=True),
    "direct_fetch": Variant("Direct fetch", "Fetch addresses RAM with the program counter",
                            direct_fetch=True),
    "combined": Variant("Both", "No B register and direct fetch", True, True),
}
