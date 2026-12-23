"""Makes copies of the RTL that Yosys can read. The originals are never changed.

Yosys does not support "import" in a module header, so the copies spell out the package
name (BUS_PC becomes sap1_pkg::BUS_PC). With checks=True the copy of cpu.sv also gets an
instance of cpu_checks, control_unit gets one extra output so it can see the state, and
ram.sv loses its starting contents so that the proof covers every program.
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RTL = ("sap1_pkg.sv", "alu.sv", "register.sv", "program_counter.sv", "ram.sv", "bus.sv",
       "control_unit.sv", "cpu.sv")
PIPELINE = ("sap1_pkg.sv", "alu.sv", "instruction_memory.sv", "data_memory.sv", "cpu.sv")


def qualify(text: str, package: str) -> str:
    names = ["bus_sel_t", *re.findall(r"\b(BUS_\w+|OP_\w+)\s*=", package)]
    text, found = re.subn(r"\n\s*import\s+sap1_pkg::\*;", "\n", text)
    if not found:
        return text
    pattern = r"//.*|(?<!::)\b(" + "|".join(names) + r")\b"
    return re.sub(pattern, lambda m: f"sap1_pkg::{m[1]}" if m[1] else m[0], text)


def _once(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"expected exactly one '{old}'")
    return text.replace(old, new)


def sources_of(variant: str = "baseline") -> list[Path]:
    """The RTL of one version: files in its folder replace the baseline files."""
    own = ROOT / "rtl_variants" / variant
    if variant != "baseline" and not own.is_dir():
        raise ValueError(f"no version called {variant}")
    return [own / name if variant != "baseline" and (own / name).exists() else ROOT / name
            for name in (PIPELINE if variant == "pipeline" else RTL)]


def bind_of(variant: str = "baseline") -> Path:
    folder = "formal" if variant == "baseline" else f"rtl_variants/{variant}"
    return ROOT / folder / "cpu_checks_bind.sv"


def prepare(folder: Path, sources: list[Path] | None = None, checks: bool = False,
            variant: str = "baseline") -> list[str]:
    folder.mkdir(parents=True, exist_ok=True)
    sources = sources or sources_of(variant)
    package = (ROOT / "sap1_pkg.sv").read_text(encoding="utf-8")
    for source in sources:
        text = source.read_text(encoding="utf-8")
        if source.name != "sap1_pkg.sv":
            text = qualify(text, package)
        if checks and source.name == "control_unit.sv":
            text = _once(text, "output logic       zero_flag\n",
                         "output logic       zero_flag,\n  output logic [2:0] f_state\n")
            text = _once(text, "logic   flags_load;", "logic   flags_load;\n  assign f_state = state;")
        if checks and source.name == "ram.sv":
            # Without starting contents the solver tries every possible program
            text, found = re.subn(r"  initial begin.*?\n  end\n", "", text, flags=re.S)
            if found != 1:
                raise ValueError("expected one initial block in ram.sv")
            extra = (ROOT / "formal" / "ram_checks.svh").read_text(encoding="utf-8")
            text = _once(text, "\nendmodule", "\n\n" + extra + "endmodule")
        if checks and source.name == "cpu.sv":
            text = _once(text, ".zero_flag(zero_flag)\n  );",
                         ".zero_flag(zero_flag), .f_state(f_state)\n  );")
            bind = bind_of(variant).read_text(encoding="utf-8")
            instance = _once(bind[bind.index("bind cpu ") + 9:], "u_control.state", "f_state")
            text = _once(text, "\nendmodule", "\n\n  " + instance + "endmodule")
            text = _once(text, "program_counter u_pc", "logic [2:0] f_state;\n  program_counter u_pc")
        (folder / source.name).write_text(text, encoding="utf-8", newline="\n")
    if checks:
        shutil.copy(ROOT / "formal" / "cpu_checks.sv", folder)
    shutil.copy(ROOT / "fibonacci.mem", folder)
    return [s.name for s in sources] + (["cpu_checks.sv"] if checks else [])


def prepare_pipeline(folder: Path, goals: int, solver: str,
                     sources: list[Path] | None = None) -> None:
    """The pipeline with its checks, set up to prove the properties whose bit in goals is 1.

    The program becomes any fixed 128 bits, and the data memory starts with any contents.
    """
    own = ROOT / "rtl_variants" / "pipeline"
    folder.mkdir(parents=True, exist_ok=True)
    package = (ROOT / "sap1_pkg.sv").read_text(encoding="utf-8")
    word = "{" + ", ".join(f"mem[{i}]" for i in range(15, -1, -1)) + "}"
    for source in [*(sources or sources_of("pipeline")), own / "pipeline_checks.sv"]:
        text = source.read_text(encoding="utf-8")
        if source.name != "sap1_pkg.sv":
            text = qualify(text, package)
        if source.name in ("instruction_memory.sv", "data_memory.sv"):
            text, found = re.subn(r"  initial begin.*?\n  end\n", "", text, flags=re.S)
            if found != 1:
                raise ValueError(f"expected one initial block in {source.name}")
            text = _once(text, "output logic [7:0] q\n",
                         "output logic [7:0] q,\n  output logic [127:0] f_mem\n")
        if source.name == "instruction_memory.sv":
            text = _once(text, "logic [7:0] mem [0:15];",
                         "(* anyconst *) logic [127:0] f_program;\n  assign f_mem = f_program;")
            text = _once(text, "mem[addr]", "f_program[{addr, 3'b000} +: 8]")
        if source.name == "data_memory.sv":
            text = _once(text, "\nendmodule", f"\n  assign f_mem = {word};\nendmodule")
        if source.name == "cpu.sv":
            text = _once(text, ".q(fetched));", ".q(fetched), .f_mem(f_imem));")
            text = _once(text, ".q(ram_q));", ".q(ram_q), .f_mem(f_dmem));")
            text = _once(text, "  // ---- IF ----\n",
                         "  logic [127:0] f_imem, f_dmem;\n  // ---- IF ----\n")
            bind = (own / "pipeline_checks_bind.sv").read_text(encoding="utf-8")
            instance = bind[bind.index("bind cpu ") + 9:]
            for name in ("imem", "dmem"):
                instance, found = re.subn(rf"\.{name}\(\{{.*?\}}\)", f".{name}(f_{name})",
                                          instance, flags=re.S)
                if found != 1:
                    raise ValueError(f"expected one .{name} in the bind file")
            instance = _once(instance, "pipeline_checks u_checks",
                             f"pipeline_checks #(.GOALS(32'h{goals:08x})) u_checks")
            text = _once(text, "\nendmodule", "\n\n  " + instance + "endmodule")
        (folder / source.name).write_text(text, encoding="utf-8", newline="\n")
    script = (ROOT / "formal" / "pipeline.sby").read_text(encoding="utf-8")
    (folder / "pipeline.sby").write_text(_once(script, "smtbmc SOLVER", f"smtbmc {solver}"),
                                         encoding="utf-8", newline="\n")
