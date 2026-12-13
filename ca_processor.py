#!/usr/bin/env python3
"""
Custom 16-bit Processor Design, Assembler and Simulation Tool
=============================================================
A custom 16-bit processor with a two-pass assembler and a
fetch-decode-execute simulator, written in Python.

Authors: Zaryab Ishaq and Rana Bilal

Design parameters (assigned inputs: a = 144, b = 157, S = 5)
  S = 5
  T = a + b + S = 144 + 157 + 5 = 306
  Opcode key K = T mod 16 = 2 (hex 2)
  Extra instruction        = SWAP rd, rs
  Program 2                = N x 7 by repeated addition
  Program 3                = Count of elements equal to 25
  Loop count N             = 5
  Memory cost M            = 3 cycles per memory access

Processor
  Word size: 16 bits, one word per instruction, written as 4 hex digits.
  Registers: R0-R7 (16 bits), plus PC and IR.
  Memory: 256 locations of 16 bits. Program from address 0, data from 128.
  Flags: Z (result is zero), N (bit 15 of result is 1). Only ADD, SUB,
         CMP and INC change the flags.
  Self-designed instruction: INC rd (opcode 1) -- rd = rd + 1, flags Z, N.

How to run
  python3 ca_processor.py
  python3 ca_processor.py --program program1
  The script assembles programs/program1.asm, program2.asm, program3.asm,
  program3_optimized.asm and swap_demo.asm, runs each one on the
  simulator, prints the listing and the full step-by-step trace, checks
  the answers, and writes the four graphs to graphs/.
  Use --program with program1, program2, program3, program3_optimized or
  swap_demo to run and trace just that program.

  No third-party package is needed to assemble or simulate; Matplotlib
  (and NumPy, which Matplotlib uses) is used only for the graphs.
"""

from pathlib import Path
import argparse
import sys

# Design parameters (assigned inputs for this processor variant)
A = 144
B = 157
S = 5
T = A + B + S    # 306
K = T % 16       # 2 -- opcode of HLT
M_DEFAULT = 2 + (B % 3)   # 3 cycles per memory access
N_LOOP = 5 + (A % 6)      # 5

# ---------------------------------------------------------------------------
# Instruction set -- opcodes counted from K = 2, wrapping F -> 0 
# ---------------------------------------------------------------------------
# Position i in this list has opcode (K + i) % 16.
MANDATORY = ["HLT", "LDI", "LD", "ST", "LDX", "STX", "MOV",
             "ADD", "SUB", "CMP", "JMP", "JZ", "JNZ", "JN"]
ASSIGNED_EXTRA = "SWAP"     # extra instruction
SELF_DESIGNED = "INC"       # self-designed instruction
ALL_INSTRUCTIONS = MANDATORY + [ASSIGNED_EXTRA, SELF_DESIGNED]

OPCODES = {name: (K + i) % 16 for i, name in enumerate(ALL_INSTRUCTIONS)}
NAMES = {code: name for name, code in OPCODES.items()}

# Format of each instruction: "register", "immediate", "jump",
# "single" (INC only) or "none" (HLT only).
FORMATS = {
    "HLT": "none",
    "LDI": "immediate", "LD": "immediate", "ST": "immediate",
    "LDX": "register", "STX": "register", "MOV": "register",
    "ADD": "register", "SUB": "register", "CMP": "register",
    "SWAP": "register",
    "JMP": "jump", "JZ": "jump", "JNZ": "jump", "JN": "jump",
    "INC": "single",
}

# Instructions that change the Z and N flags.
FLAG_CHANGING = {"ADD", "SUB", "CMP", "INC"}

# Instructions that access memory (cost M cycles, count as one access).
MEMORY_INSTRUCTIONS = {"LD", "ST", "LDX", "STX"}

# Instructions that take a register pair (rd, rs).
REGISTER_PAIR = {"LDX", "STX", "MOV", "ADD", "SUB", "CMP", "SWAP"}


# ---------------------------------------------------------------------------
# Small parsing helpers
# ---------------------------------------------------------------------------
def parse_number(text, line_no):
    """Parse a decimal number (or 0x... hex) from an operand."""
    text = text.strip()
    try:
        if text.lower().startswith("0x"):
            return int(text, 16)
        return int(text, 10)
    except ValueError:
        raise ValueError(f"Line {line_no}: '{text}' is not a number")


def parse_register(text, line_no):
    """Parse 'R0'..'R7' (case-insensitive) to a register number 0..7."""
    text = text.strip().upper()
    if len(text) == 2 and text[0] == "R" and text[1].isdigit():
        number = int(text[1])
        if 0 <= number <= 7:
            return number
    raise ValueError(f"Line {line_no}: '{text}' is not a register R0-R7")


def strip_comment(line):
    """Remove a ';' comment. Everything from ';' to end of line is ignored."""
    return line.split(";", 1)[0].strip()

# ---------------------------------------------------------------------------
# Assembler -- two passes 
#
# Pass 1: remove comments, record every label with its address, collect
#         DATA values. A label's address is the address of the next
#         instruction after it. DATA takes no program address.
# Pass 2: convert each instruction into one 16-bit word using the three
#         formats (plus the single-operand format for INC).
# ---------------------------------------------------------------------------
def assemble(lines):
    """Assemble a list of source lines.

    Returns (words, listing, data, labels) where:
      words   -- list of 16-bit machine-code words, one per instruction
      listing -- list of (address, word, source_line) for printing
      data    -- dict {memory_address: value} from DATA directives
      labels  -- dict {label_name: instruction_address}
    """
    # ---- Pass 1: labels and DATA -------------------------------------
    labels = {}
    data = {}
    # (line_no, cleaned_source) for every real instruction, in order.
    instructions = []
    address = 0

    for line_no, raw in enumerate(lines, start=1):
        line = strip_comment(raw)
        if not line:
            continue

        # DATA directive:  DATA 128: 144, 157, 25, ...
        # It is not an instruction, so it takes no address and no cycles.
        if line.upper().startswith("DATA"):
            rest = line[4:].strip()
            if ":" not in rest:
                raise ValueError(f"Line {line_no}: DATA needs 'address: values'")
            addr_text, values_text = rest.split(":", 1)
            base = parse_number(addr_text, line_no)
            if not 0 <= base <= 255:
                raise ValueError(f"Line {line_no}: DATA address {base} out of range 0-255")
            for value_text in values_text.split(","):
                value_text = value_text.strip()
                if not value_text:
                    continue
                value = parse_number(value_text, line_no)
                if not 0 <= value <= 0xFFFF:
                    raise ValueError(f"Line {line_no}: DATA value {value} out of range 0-65535")
                data[base] = value
                base += 1
            continue

        # Label:  LOOP:            (label alone on a line)
        #         LOOP: ADD ...    (label plus an instruction)
        while ":" in line:
            label, rest = line.split(":", 1)
            label = label.strip()
            if not label.replace("_", "").isalnum() or not label[0].isalpha():
                raise ValueError(f"Line {line_no}: bad label '{label}'")
            label = label.upper()
            if label in labels:
                raise ValueError(f"Line {line_no}: label '{label}' defined twice")
            labels[label] = address
            line = rest.strip()
            if not line:
                break
        if not line:
            continue

        instructions.append((line_no, line))
        address += 1

    # ---- Pass 2: encode each instruction ------------------------------
    words = []
    listing = []

    for line_no, line in instructions:
        # Split on commas and whitespace: "ADD R3, R2" -> ["ADD", "R3", "R2"]
        tokens = line.replace(",", " ").split()
        mnemonic = tokens[0].upper()
        if mnemonic not in OPCODES:
            raise ValueError(f"Line {line_no}: unknown instruction '{tokens[0]}'")
        opcode = OPCODES[mnemonic]
        fmt = FORMATS[mnemonic]
        operands = tokens[1:]
        addr = len(words)

        if fmt == "none":                       # HLT
            if operands:
                raise ValueError(f"Line {line_no}: HLT takes no operand")
            word = opcode << 12

        elif fmt == "immediate":                # LDI / LD / ST
            if len(operands) != 2:
                raise ValueError(f"Line {line_no}: {mnemonic} needs 'rd, value'")
            rd = parse_register(operands[0], line_no)
            value = parse_number(operands[1], line_no)
            if not 0 <= value <= 255:
                raise ValueError(
                    f"Line {line_no}: {mnemonic} value {value} out of range 0-255 "
                    f"(LDI can only load 0-255; use DATA + LD for larger values)")
            word = (opcode << 12) | (rd << 8) | value

        elif fmt == "register":                 # LDX/STX/MOV/ADD/SUB/CMP/SWAP
            if len(operands) != 2:
                raise ValueError(f"Line {line_no}: {mnemonic} needs 'rd, rs'")
            rd = parse_register(operands[0], line_no)
            rs = parse_register(operands[1], line_no)
            word = (opcode << 12) | (rd << 8) | (rs << 4)

        elif fmt == "single":                   # INC rd
            if len(operands) != 1:
                raise ValueError(f"Line {line_no}: INC needs one register")
            rd = parse_register(operands[0], line_no)
            word = (opcode << 12) | (rd << 8)

        elif fmt == "jump":                     # JMP / JZ / JNZ / JN
            if len(operands) != 1:
                raise ValueError(f"Line {line_no}: {mnemonic} needs one target")
            target = operands[0].upper()
            if target in labels:
                target_address = labels[target]
            else:
                target_address = parse_number(operands[0], line_no)
            if not 0 <= target_address <= 255:
                raise ValueError(f"Line {line_no}: jump target {target_address} out of range")
            word = (opcode << 12) | target_address

        else:                                   # pragma: no cover
            raise ValueError(f"Line {line_no}: no format for {mnemonic}")

        words.append(word & 0xFFFF)
        listing.append((addr, word & 0xFFFF, line))

    return words, listing, data, labels


def print_listing(name, listing):
    """Print the assembler's listing: address, machine code, source line."""
    print(f"--- Listing: {name} ---")
    print(f"{'Addr':>4}  {'Code':>4}  Source")
    for addr, word, line in listing:
        print(f"{addr:4d}  {word:04X}  {line}")
    print(f"({len(listing)} instructions)")
    print()

# ---------------------------------------------------------------------------
# Simulator -- fetch, decode, execute, directly from the machine code
# . The simulator never looks at the assembly text: it
# loads the words the assembler produced into memory and runs them.
# ---------------------------------------------------------------------------
class Simulator:
    """A 16-bit CPU: 8 registers, 256 words of memory, Z and N flags."""

    def __init__(self, words, data=None, memory_cost=M_DEFAULT):
        self.memory_cost = memory_cost
        self.memory = [0] * 256
        for i, word in enumerate(words):
            self.memory[i] = word & 0xFFFF
        for address, value in (data or {}).items():
            self.memory[address] = value & 0xFFFF
        self.registers = [0] * 8
        self.pc = 0
        self.ir = 0
        self.flags = {"Z": 0, "N": 0}
        # Performance counters 
        self.cycles = 0
        self.instruction_count = 0
        self.memory_accesses = 0
        self.mix = {}          # how many times each instruction ran
        self.trace = []        # one entry per executed step
        self.halted = False

    # -- flags ------------------------------------------------------------
    def _set_flags(self, result):
        """Set Z and N from a 16-bit result, exactly as ADD/SUB/CMP/INC do."""
        result &= 0xFFFF
        self.flags["Z"] = 1 if result == 0 else 0
        self.flags["N"] = 1 if (result >> 15) & 1 else 0

    # -- one step ---------------------------------------------------------
    def step(self):
        """Fetch, decode and execute one instruction. Returns False on HLT."""
        pc_here = self.pc
        self.ir = self.memory[self.pc]          # fetch
        self.pc += 1
        word = self.ir

        opcode = (word >> 12) & 0xF             # decode: top nibble
        rd = (word >> 8) & 0xF
        rs = (word >> 4) & 0xF
        value = word & 0xFF
        if opcode not in NAMES:
            raise ValueError(f"PC {pc_here}: unknown opcode {opcode:X} in {word:04X}")
        op = NAMES[opcode]

        # Human-readable form of this instruction, for the trace.
        if op in REGISTER_PAIR:
            text = f"{op} R{rd}, R{rs}"
        elif op in ("LDI", "LD", "ST"):
            text = f"{op} R{rd}, {value}"
        elif op in ("JMP", "JZ", "JNZ", "JN"):
            text = f"{op} {value}"
        elif op == "INC":
            text = f"INC R{rd}"
        else:  # HLT
            text = "HLT"

        jump_taken = False

        # -- execute ------------------------------------------------------
        if op == "HLT":
            pass
        elif op == "LDI":
            self.registers[rd] = value
        elif op == "LD":
            self.registers[rd] = self.memory[value]
            self.memory_accesses += 1
        elif op == "ST":
            self.memory[value] = self.registers[rd]
            self.memory_accesses += 1
        elif op == "LDX":
            self.registers[rd] = self.memory[self.registers[rs] & 0xFF]
            self.memory_accesses += 1
        elif op == "STX":
            self.memory[self.registers[rs] & 0xFF] = self.registers[rd]
            self.memory_accesses += 1
        elif op == "MOV":
            self.registers[rd] = self.registers[rs]
        elif op == "ADD":
            result = (self.registers[rd] + self.registers[rs]) & 0xFFFF
            self.registers[rd] = result
            self._set_flags(result)
        elif op == "SUB":
            result = (self.registers[rd] - self.registers[rs]) & 0xFFFF
            self.registers[rd] = result
            self._set_flags(result)
        elif op == "CMP":
            # Compute rd - rs, keep only the flags, do not store the result.
            self._set_flags(self.registers[rd] - self.registers[rs])
        elif op == "JMP":
            self.pc = value
            jump_taken = True
        elif op == "JZ":
            if self.flags["Z"] == 1:
                self.pc = value
                jump_taken = True
        elif op == "JNZ":
            if self.flags["Z"] == 0:
                self.pc = value
                jump_taken = True
        elif op == "JN":
            if self.flags["N"] == 1:
                self.pc = value
                jump_taken = True
        elif op == "SWAP":
            self.registers[rd], self.registers[rs] = (
                self.registers[rs], self.registers[rd])
        elif op == "INC":
            result = (self.registers[rd] + 1) & 0xFFFF
            self.registers[rd] = result
            self._set_flags(result)
        else:  # pragma: no cover -- every opcode is handled above
            raise ValueError(f"PC {pc_here}: no execute rule for {op}")

        # -- cycle cost  -------------------------------------------
        if op in MEMORY_INSTRUCTIONS:
            cost = self.memory_cost
        elif op in ("JMP", "JZ", "JNZ", "JN") and jump_taken:
            cost = 2
        else:
            cost = 1            # everything else, incl. a jump not taken
        self.cycles += cost
        self.instruction_count += 1
        self.mix[op] = self.mix.get(op, 0) + 1

        # Trace entry: PC, IR, instruction, registers, flags, total cycles.
        self.trace.append({
            "step": self.instruction_count,
            "pc": pc_here, "ir": word, "text": text,
            "registers": list(self.registers),
            "z": self.flags["Z"], "n": self.flags["N"],
            "cycles": self.cycles,
        })
        if op == "HLT":
            self.halted = True
            return False
        return True

    def run(self, max_steps=10000):
        """Run until HLT (or max_steps, which guards against a bad jump)."""
        steps = 0
        while steps < max_steps:
            steps += 1
            if not self.step():
                return
        raise RuntimeError(f"Did not halt within {max_steps} steps (bad jump?)")

    @property
    def cpi(self):
        """Cycles per instruction."""
        return self.cycles / self.instruction_count if self.instruction_count else 0.0

    def print_trace(self):
        """Print the full trace, one line per step ."""
        print("--- Execution trace (registers R0-R7, flags Z and N, total cycles) ---")
        reg_header = " ".join(f"{'R' + str(i):>5}" for i in range(8))
        header = (f"{'Step':>4} {'PC':>3} {'IR':>4}  {'Instruction':<14} "
                  f"{reg_header}  {'Z':>1} {'N':>1} {'Cycles':>6}")
        print(header)
        for entry in self.trace:
            regs = " ".join(f"{r:5d}" for r in entry["registers"])
            print(f"{entry['step']:4d} {entry['pc']:3d} {entry['ir']:04X}  "
                  f"{entry['text']:<14} {regs}  {entry['z']:>1} {entry['n']:>1} {entry['cycles']:6d}")
        print()


def run_program(name, source_lines, memory_cost=M_DEFAULT, show_trace=True):
    """Assemble one program from its source lines and run it.

    Returns the finished Simulator. Prints the header, listing,
    trace and a one-line result summary.
    """
    print(f"===== {name} (M = {memory_cost}) =====")
    words, listing, data, labels = assemble(source_lines)
    print_listing(name, listing)
    sim = Simulator(words, data, memory_cost=memory_cost)
    sim.run()
    if show_trace:
        sim.print_trace()
    print(f"Result: {sim.instruction_count} instructions, {sim.cycles} cycles, "
          f"CPI = {sim.cpi:.2f}, {sim.memory_accesses} memory accesses")
    final_regs = ", ".join(f"R{i}={v}" for i, v in enumerate(sim.registers))
    print(f"Final registers: {final_regs}")
    mix_text = ", ".join(f"{name} x{count}"
                         for name, count in sorted(sim.mix.items()))
    print(f"Instruction mix: {mix_text}")
    print()
    return sim

# ---------------------------------------------------------------------------
# Performance graphs  -- Matplotlib, saved to graphs/
#   1. Bar chart: total cycles of Program 1, 2 and 3.
#   2. Bar chart: Program 3 original vs optimized (total cycles).
#   3. Pie chart: instruction mix of Program 3 (original).
#   4. Line graph: total cycles of each program as M runs from 1 to 5.
# ---------------------------------------------------------------------------
def make_graphs(results, m_experiment, out_dir):
    """Draw the four graphs. `results` maps program name -> Simulator."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("Matplotlib is not installed, so no graphs were drawn.")
        print("Install it with: pip install matplotlib")
        return
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Total cycles per program ---------------------------------------
    names = ["Program 1", "Program 2", "Program 3"]
    cycles = [results["Program 1"].cycles, results["Program 2"].cycles,
              results["Program 3"].cycles]
    plt.figure()
    plt.bar(names, cycles)
    plt.title("Total Cycles per Program (M = 3)")
    plt.ylabel("Total cycles")
    for name, value in zip(names, cycles):
        plt.text(name, value + 1, str(value), ha="center")
    plt.tight_layout()
    plt.savefig(out_dir / "bar_cycles_per_program.png", dpi=150)
    plt.close()

    # 2. Original vs optimized (Program 3) -------------------------------
    plt.figure()
    plt.bar(["Program 3\noriginal", "Program 3\noptimized"],
            [results["Program 3"].cycles, results["Program 3 (optimized)"].cycles])
    plt.title("Total Cycles: Program 3 Original vs Optimized (M = 3)")
    plt.ylabel("Total cycles")
    for label, value in [("Program 3\noriginal", results["Program 3"].cycles),
                         ("Program 3\noptimized", results["Program 3 (optimized)"].cycles)]:
        plt.text(label, value + 1, str(value), ha="center")
    plt.tight_layout()
    plt.savefig(out_dir / "bar_optimized_vs_original.png", dpi=150)
    plt.close()

    # 3. Instruction mix, Program 3 (original) ---------------------------
    mix = results["Program 3"].mix
    plt.figure()
    plt.pie(list(mix.values()), labels=list(mix.keys()), autopct="%1.0f%%")
    plt.title("Instruction Mix -- Program 3 (original)")
    plt.tight_layout()
    plt.savefig(out_dir / "pie_instruction_mix_p3.png", dpi=150)
    plt.close()

    # 4. Effect of memory speed: M = 1..5 --------------------------------
    plt.figure()
    for name, series in m_experiment.items():
        plt.plot([1, 2, 3, 4, 5], series, marker="o", label=name)
    plt.title("Total Cycles vs Memory Cost M")
    plt.xlabel("Memory cost M (cycles per memory access)")
    plt.ylabel("Total cycles")
    plt.xticks([1, 2, 3, 4, 5])
    plt.legend()
    plt.grid(True)
    plt.tight_layout()
    plt.savefig(out_dir / "line_cycles_vs_memory_cost.png", dpi=150)
    plt.close()
    print(f"Graphs written to {out_dir}/")


# ---------------------------------------------------------------------------
# Main: assemble and run everything, check the answers, draw the graphs
# ---------------------------------------------------------------------------
def load_program(filename):
    """Read one .asm file from programs/ next to this script."""
    path = Path(__file__).resolve().parent / "programs" / filename
    return path.read_text(encoding="utf-8").splitlines()


def main():
    parser = argparse.ArgumentParser(description="Assemble and simulate the lab programs.")
    parser.add_argument(
        "--program",
        choices=["program1", "program2", "program3", "program3_optimized", "swap_demo"],
        help="run only this .asm file (without generating comparison graphs)",
    )
    args = parser.parse_args()

    base = Path(__file__).resolve().parent
    print("Custom 16-bit Processor -- Assembler and Simulator")
    print("Zaryab Ishaq | Rana Bilal")
    print(f"Parameters: a={A}, b={B}, S={S}, T={T}, K={K}, N={N_LOOP}, M={M_DEFAULT}")
    print(f"Opcode key K = {K}; assigned extra = SWAP; self-designed = INC")
    print(f"Opcodes: { {name: format(code, 'X') for name, code in OPCODES.items()} }")
    print()

    programs = [
        ("Program 1", "program1.asm", {200: 301, 201: 0xFFF3}),
        ("Program 2", "program2.asm", {250: 35}),
        ("Program 3", "program3.asm", {251: 2}),
        ("Program 3 (optimized)", "program3_optimized.asm", {251: 2}),
        ("SWAP demo", "swap_demo.asm", {200: 20, 201: 10}),
    ]

    if args.program:
        selected = next(program for program in programs if program[1] == f"{args.program}.asm")
        name, filename, expected = selected
        sim = run_program(name, load_program(filename))
        for address, want in expected.items():
            got = sim.memory[address]
            status = "OK" if got == want else "MISMATCH"
            print(f"  Check memory[{address}]: got {got} (0x{got:04X}), "
                  f"expected {want} (0x{want:04X}) -- {status}")
            assert got == want, f"{name}: memory[{address}] = {got}, expected {want}"
        print("\nAll checks passed for this program.")
        return

    results = {}
    for name, filename, expected in programs:
        sim = run_program(name, load_program(filename))
        results[name] = sim
        # Check the answer in memory -- the specification's correctness test.
        for address, want in expected.items():
            got = sim.memory[address]
            status = "OK" if got == want else "MISMATCH"
            print(f"  Check memory[{address}]: got {got} (0x{got:04X}), "
                  f"expected {want} (0x{want:04X}) -- {status}")
            assert got == want, f"{name}: memory[{address}] = {got}, expected {want}"
        print()

    # Summary table -------------------------------------------------------
    print("===== Summary (M = 3) =====")
    print(f"{'Program':<24} {'Instr':>5} {'Cycles':>6} {'CPI':>5} {'MemAcc':>6}")
    for name in ["Program 1", "Program 2", "Program 3",
                 "Program 3 (optimized)", "SWAP demo"]:
        sim = results[name]
        print(f"{name:<24} {sim.instruction_count:5d} {sim.cycles:6d} "
              f"{sim.cpi:5.2f} {sim.memory_accesses:6d}")
    p3, p3o = results["Program 3"], results["Program 3 (optimized)"]
    print(f"\nOptimized Program 3 saves {p3.instruction_count - p3o.instruction_count} "
          f"instructions and {p3.cycles - p3o.cycles} cycles "
          f"({p3.cycles} -> {p3o.cycles}).")
    print()

    # Memory-speed experiment: re-run each program with M = 1..5 ---------
    # (Silent re-runs: no trace printed, only the cycle totals are kept.)
    print("===== Effect of memory cost M (re-running each program) =====")
    m_experiment = {}
    for name, filename, _ in programs[:4]:   # the three programs + optimized
        series = []
        for m in [1, 2, 3, 4, 5]:
            words, _, data, _ = assemble(load_program(filename))
            sim = Simulator(words, data, memory_cost=m)
            sim.run()
            series.append(sim.cycles)
        m_experiment[name] = series
        print(f"{name:<24} cycles for M = 1..5: {series}")
    print()

    make_graphs(results, m_experiment, base / "graphs")
    print("All checks passed: every program gives its expected answer.")


if __name__ == "__main__":
    main()
