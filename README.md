# Custom 16-bit Processor

A custom 16-bit processor designed from scratch, with a **two-pass assembler**
and a **fetch–decode–execute simulator** written in Python — plus a dark-themed
Tkinter GUI, five assembly programs, performance analysis, and 8086 versions of
two programs for cross-verification in EMU8086.

## Highlights

- **16-bit ISA** — 8 general-purpose registers (`R0`–`R7`), program counter and
  instruction register, 256 × 16-bit memory, `Z` and `N` flags
- **16 instructions** — 14 core instructions plus `SWAP` and a self-designed
  `INC rd` instruction
- **Two-pass assembler** — labels, `DATA` directives, and one 16-bit machine-code
  word per instruction (shown as 4 hex digits)
- **Simulator runs machine code only** — it decodes the assembled words, never
  the assembly text, and prints a full step-by-step trace (PC, IR, registers,
  flags, cumulative cycles)
- **Self-checking** — every program's result is asserted against its expected
  value in memory; the run ends with `All checks passed`
- **Performance analysis** — instruction counts, cycles, CPI, instruction mix,
  four Matplotlib graphs, and a memory-cost sweep (`M = 1..5`)
- **GUI** — animated dark theme, register/flag change highlighting, single-step
  and auto-step execution, trace table, and a graphs tab

## Architecture

| Component | Specification |
|---|---|
| Word size | 16 bits (one word per instruction) |
| Registers | `R0`–`R7` (16-bit), plus `PC` and `IR` |
| Memory | 256 locations × 16 bits — program from address 0, data from 128 |
| Flags | `Z` (result is zero), `N` (bit 15 of result is 1) |
| Flag-changing instructions | `ADD`, `SUB`, `CMP`, `INC` only |
| Cycle costs | 1 cycle for register/immediate instructions, `M = 3` cycles for memory access (`LD`, `ST`, `LDX`, `STX`), 2 cycles for a taken jump |

### Instruction set

Opcodes are assigned from a design key `K = 2`, counting up and wrapping
`F → 0`, which is why `SWAP` and `INC` land on opcodes `0` and `1`.

| Opcode (hex) | Instruction | Format | Meaning |
|---|---|---|---|
| 2 | `HLT` | — | Halt |
| 3 | `LDI rd, imm` | immediate | `rd = imm` (0–255) |
| 4 | `LD rd, addr` | immediate | `rd = memory[addr]` |
| 5 | `ST rd, addr` | immediate | `memory[addr] = rd` |
| 6 | `LDX rd, rs` | register | `rd = memory[rs]` |
| 7 | `STX rd, rs` | register | `memory[rs] = rd` |
| 8 | `MOV rd, rs` | register | `rd = rs` |
| 9 | `ADD rd, rs` | register | `rd = rd + rs`, sets `Z`, `N` |
| A | `SUB rd, rs` | register | `rd = rd - rs`, sets `Z`, `N` |
| B | `CMP rd, rs` | register | Compare `rd - rs`, sets `Z`, `N` |
| C | `JMP label` | jump | Unconditional jump |
| D | `JZ label` | jump | Jump if `Z = 1` |
| E | `JNZ label` | jump | Jump if `Z = 0` |
| F | `JN label` | jump | Jump if `N = 1` |
| 0 | `SWAP rd, rs` | register | Exchange `rd` and `rs` |
| 1 | `INC rd` | single | `rd = rd + 1`, sets `Z`, `N` (self-designed) |

`INC` was designed for this processor because the loop counter, array pointer
and running count in Programs 2 and 3 all advance by one — it replaces an
`LDI` + `ADD` pair (and the register holding the constant 1) with a single
1-cycle instruction.

## Programs and verified results

Design inputs for this processor variant: `a = 144`, `b = 157`, loop count
`N = 5`, memory cost `M = 3` cycles.

| Program | Task | Result | Instructions | Cycles | CPI |
|---|---|---|---:|---:|---:|
| Program 1 | `a + b` and `a - b` | `memory[200] = 301`, `memory[201] = -13` | 9 | 17 | 1.89 |
| Program 2 | `N × 7` by repeated addition | `memory[250] = 35` | 27 | 33 | 1.22 |
| Program 3 | Count elements equal to 25 in an 8-element array | `memory[251] = 2` | 66 | 97 | 1.47 |
| Program 3 (optimized) | Same task using `INC` + pointer-end check | `memory[251] = 2` | 56 | 87 | 1.55 |
| SWAP demo | Exchange two registers | `memory[200] = 20`, `memory[201] = 10` | 6 | 10 | 1.67 |

The optimized Program 3 saves **10 instructions and 10 cycles** (97 → 87).
Its CPI is slightly higher (1.55 vs 1.47) because only 1-cycle instructions
were removed, so the remaining 3-cycle memory accesses form a larger share —
total cycles, not CPI, is the win.

Programs 2 and 3 are also written in 8086 assembly (`emu8086/`) and give the
same answers in EMU8086 (`RESULT = 35`, `COUNT = 2`), verifying the custom
processor against a real architecture.

## Getting started

Requires Python 3. The assembler, simulator and GUI use only the standard
library; Matplotlib is needed solely for the performance graphs.

```bash
pip install -r requirements.txt   # optional, graphs only

python3 ca_processor.py                      # assemble + run all programs, draw graphs
python3 ca_processor.py --program program1   # run a single program
python3 ca_gui.py                            # launch the GUI
```

`--program` accepts `program1`, `program2`, `program3`,
`program3_optimized` or `swap_demo`. A complete run — listings, traces,
checks and summary — is saved in [`docs/sample_output.txt`](docs/sample_output.txt).

## Project structure

```
├── ca_processor.py            # Two-pass assembler + simulator + graphs
├── ca_gui.py                  # Tkinter GUI (imports ca_processor)
├── programs/                  # Assembly programs for the custom ISA
│   ├── program1.asm           #   a + b, a - b
│   ├── program2.asm           #   N × 7 by repeated addition
│   ├── program3.asm           #   Count of 25s (original)
│   ├── program3_optimized.asm #   Count of 25s (INC-optimized)
│   └── swap_demo.asm          #   SWAP demonstration
├── emu8086/                   # 8086 versions for EMU8086 verification
│   ├── program2_8086.asm
│   └── program3_8086.asm
├── docs/
│   └── sample_output.txt      # Full verified run output
├── graphs/                    # Performance graphs (generated on run)
└── requirements.txt
```

## How it works

1. **Pass 1** of the assembler strips comments, records every label with its
   address, and collects `DATA` values into memory.
2. **Pass 2** encodes each instruction into one 16-bit word:
   `opcode (4 bits) | rd (4 bits) | operand (8 bits)` — for register-pair
   instructions the operand byte holds `rs` in its high nibble.
3. The **simulator** fetches the word at `PC` into `IR`, decodes the opcode,
   executes it, updates flags and cycle count, and records a trace entry —
   exactly the fetch–decode–execute cycle of the hardware it models.
4. After each program halts, the expected memory values are checked and the
   performance summary (instructions, cycles, CPI, memory accesses,
   instruction mix) is printed. The memory-cost sweep re-runs every program
   with `M = 1..5` to show how cycle counts scale with memory latency.

## Authors

- **Zaryab Ishaq**
- **Rana Bilal**

## Tech stack

Python 3 · Tkinter (GUI) · Matplotlib (graphs) · EMU8086 (verification)
