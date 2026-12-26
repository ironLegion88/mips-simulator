# Instruction set modules, version 1

An instruction set in Opcodile is a module: files that describe it, Python code that assembles and runs its programs, and TypeScript code that shows them. The rest of the app knows an instruction set only through the two interfaces described here.

Read this if you want to add an instruction set, or change what the app asks of one. It assumes that you know the instruction set, Python and TypeScript.

MIPS32 is the only module so far. Version 1 is therefore what MIPS32 provides, checked against a small part of RV32I ([`backend/tests/rv32i.py`](../../backend/tests/rv32i.py)): its tables are generated, its words decoded and its hazards found, but it runs no programs. [What does not fit yet](#what-does-not-fit-yet) lists what a second module will change.

## The parts

| Where | What | Written by |
|---|---|---|
| `isa/<id>/` | `instructions.toml`, `registers.toml` and `environment.toml` | hand |
| `isa/<id>/` | `table.json`, the same as one file for other tools; `golden.json`, one word per instruction for testing decoders | `tools/gen_isa.py` |
| `backend/isa/<id>/` | `_table.py` | `tools/gen_isa.py` |
| `backend/isa/<id>/` | the assembler, the disassembler and the machine; `__init__.py` with `MODULE` | hand |
| `frontend/src/isa/<id>/` | `table.generated.ts` | `tools/gen_isa.py` |
| `frontend/src/isa/<id>/` | the decoder, the datapath figure, the panels, the editor's language, examples and texts; `index.ts` | hand |

Two registries name the modules: `MODULES` in [`backend/isa/__init__.py`](../../backend/isa/__init__.py) and in [`frontend/src/isa/index.ts`](../../frontend/src/isa/index.ts). `<id>` is the same everywhere, for example `mips32`.

## The data

The TOML files say everything about an instruction set that is not behaviour. The comment at the top of each file in [`isa/mips32/`](../../isa/mips32/) explains its keys. `python tools/gen_isa.py` checks the files and writes the tables that the code reads; nothing reads TOML at run time.

The following three files are a complete description of four instructions of RV32I. A test builds them.

```toml
# instructions.toml
[isa]
id = "rv32i"
name = "RV32I"
word_bits = 32
byte_order = "little"
classes = ["alu", "load", "branch", "jump"]
paths = ["rtype", "load", "branch", "jal"]

[formats.R]
fields = { funct7 = "31:25", rs2 = "24:20", rs1 = "19:15", funct3 = "14:12", rd = "11:7", opcode = "6:0" }
key = ["opcode", "funct3", "funct7"]
sources = ["rs1", "rs2"]

[formats.I]
fields = { imm = "31:20", rs1 = "19:15", funct3 = "14:12", rd = "11:7", opcode = "6:0" }
key = ["opcode", "funct3"]
sources = ["rs1"]

# The offset is split over the word: bit 31 holds its bit 12, bits 30 to 25 hold bits 10 to 5, and so on
[formats.B]
fields = { imm = ["31:31>12", "30:25>10:5", "11:8>4:1", "7:7>11"], rs2 = "24:20", rs1 = "19:15", funct3 = "14:12", opcode = "6:0" }
key = ["opcode", "funct3"]
sources = ["rs1", "rs2"]

[formats.J]
fields = { imm = ["31>20", "30:21>10:1", "20>11", "19:12>19:12"], rd = "11:7", opcode = "6:0" }
key = ["opcode"]

[operand_types]
x = { kind = "register", file = "gpr" }
simm12 = { kind = "immediate", bits = 12, signed = true }
# Counted from the branch itself. A MIPS32 branch has base = "pc+4" and scale = 4
b13 = { kind = "pcrel", bits = 13, base = "pc", scale = 1 }
j21 = { kind = "pcrel", bits = 21, base = "pc", scale = 1 }
# An operand that names a CSR, for instructions such as csrrw, is { kind = "register", file = "csr" }

[[instruction]]
name = "add"
format = "R"
fixed = { opcode = 0x33, funct3 = 0, funct7 = 0 }
syntax = "rd, rs1, rs2"
operands = { rd = "x", rs1 = "x", rs2 = "x" }
reads = ["rs1", "rs2"]
writes = ["rd"]
class = "alu"
path = "rtype"
rtl = "{rd} ← {rs1} + {rs2}"

[[instruction]]
name = "lw"
format = "I"
fixed = { opcode = 0x03, funct3 = 2 }
syntax = "rd, offset(rs1)"
operands = { rd = "x", offset = { type = "simm12", field = "imm" }, rs1 = "x" }
reads = ["rs1"]
writes = ["rd"]
class = "load"
path = "load"
memory = { size = 4 }

[[instruction]]
name = "beq"
format = "B"
fixed = { opcode = 0x63, funct3 = 0 }
syntax = "rs1, rs2, offset"
operands = { rs1 = "x", rs2 = "x", offset = { type = "b13", field = "imm" } }
reads = ["rs1", "rs2"]
class = "branch"
path = "branch"

[[instruction]]
name = "jal"
format = "J"
fixed = { opcode = 0x6f }
syntax = "rd, offset"
operands = { rd = "x", offset = { type = "j21", field = "imm" } }
writes = ["rd"]
class = "jump"
path = "jal"
```

```toml
# registers.toml
[[file]]
id = "gpr"
count = 32
width = 32
names = ["zero", "ra", "sp", "gp", "tp", "t0", "t1", "t2", "s0", "s1", "a0", "a1", "a2", "a3", "a4", "a5",
         "a6", "a7", "s2", "s3", "s4", "s5", "s6", "s7", "s8", "s9", "s10", "s11", "t3", "t4", "t5", "t6"]
numeric = "x"
zero = 0
timing_base = 0
at_load = { 2 = 0x7fffeffc, 3 = 0x10008000 }
pointers = { stack = 2, global = 3, frame = 8 }

[file.roles]
0 = "always zero"
1-31 = "general"

# Only some of the 4,096 numbers are registers. Without a timing_base the pipeline does not track them
[[file]]
id = "csr"
count = 4096
width = 32
names = { 773 = "mtvec", 833 = "mepc", 834 = "mcause" }
```

```toml
# environment.toml
syscall_number = "gpr.a7"

[start]
text = 0x00400000
data = 0x10010000
heap = 0x10040000

[[segment]]
id = "text"
first = 0x00400000
last = 0x0fffffff
access = ["fetch"]

[[segment]]
id = "data"
first = 0x10000000
last = 0x7fffffff
access = ["load", "store"]

[[region]]
id = "stack"
label = "stack"
first = 0x7f000000
name = "Stack"
note = "grows down from here"
base = 0x7fffeffc
pointer = "gpr.sp"

[[region]]
id = "data"
label = ".data"
first = 0x10000000
name = "Static data (.data)"
note = "variables and strings"
base = 0x10010000

[[region]]
id = "text"
label = ".text"
first = 0
name = "Program text (.text)"
note = "your instructions"
base = 0x00400000
pointer = "pc"

[exceptions]
vector = 0x00400000

[[exceptions.cause]]
code = 8
name = "ecall"
text = "environment call"
trap = "ecall"

[[syscall]]
number = 1
name = "PrintInt"
args = "a0 = integer"
```

Some names mean something to the shared code:

- **The register file `gpr`** holds the general registers. Every instruction set has one, and its `pointers` name the stack pointer.
- **The regions `text` and `stack`**: the Memory page shows the first as instructions, and opens the second where the stack pointer is.
- **The classes** `load`, `store`, `branch` and `jump` decide how the pipeline model treats an instruction. A class must be one of those that the Profile page counts: these four, `alu`, `muldiv`, `fp`, `syscall` and `other`.
- **`unit`**, `multiply` or `divide`, marks an instruction whose cycles in EX the user can choose. Any other instruction takes one.
- **`reads` and `writes`** are what the pipeline model works out hazards and forwarding from. It leaves out the registers of a file without a `timing_base`: an instruction that reads a CSR never waits for one that writes it.
- **Branches, and jumps that read a register of `gpr`,** need their registers in ID, one stage earlier than other instructions. It makes no difference whether the register is an operand or is only listed in `reads`.
- **The kind `pcrel`** of an operand gives the target of a branch or a jump. An instruction without such an operand, such as `jalr`, has no target that can be read from its word; the pipeline model takes the address that the program went to.
- **`opcode_names` and `unmatched_classes`**, two optional tables under `[isa]`, name a word that matches no instruction by its opcode, and give it a class. Any other word of that kind is "unknown", of the class `other`.
- **`sources`** of a format say which ALU input a register goes to: the first field to the first input, any other to the second. For registers that an instruction uses without naming them, such as `"gpr.ra"`, the order in `reads` decides. An instruction that reads one register and is not of the class `alu` gets it on the first input.
- **`path`** is for your datapath figure alone; the shared code does not read it.

## The Python side

[`backend/isa/base.py`](../../backend/isa/base.py) has the interfaces, with a comment on each member. `MODULE` in `backend/isa/<id>/__init__.py` provides `IsaModule`:

| Member | What |
|---|---|
| `id`, `name` | `"rv32i"`, `"RV32I"` |
| `table`, `registers`, `environment` | the generated `_table.py`, and `REGISTERS` and `ENVIRONMENT` in it |
| `assembler()` | an object whose `assemble(source)` takes a text or a list of files |
| `disassembler()` | an object whose `disassemble(lines)` takes words in hex |
| `machine()` | a simulator, which holds the program it runs |

Import the assembler and the machine inside these three methods: their files import the package for its tables.

**The assembler** returns a dict that goes to the page as it is, `AssembleResult` in [`frontend/src/lib/types.ts`](../../frontend/src/lib/types.ts): the words, the data segment in hex, the line of each address, the entry point and the errors. An error has a `line` and a `message`, and the page shows both. There is no shared assembler yet; the one of MIPS32 is all its own.

**The machine** inherits `MachineBase` from [`backend/machine.py`](../../backend/machine.py), which has the run loop, breakpoints and watchpoints, the timing configuration, the console's text and the page's view of memory. The comment on that class lists the attributes that `__init__` and `reset` have to set for it. The machine provides the rest:

- `load_program` and `reset`, and `start_registers` for the header of a trace.
- `retire_next`, which executes one instruction and then
  - leaves a `RetireRecord` ([`backend/trace.py`](../../backend/trace.py)) in `retired` with everything that the instruction did;
  - gives that record to the timing model, `self.timing.record()`, which returns a token for undoing it;
  - appends it to `exec_trace`, which is replayed when the user changes a timing setting. Beyond `MAX_RETAINED_TRACE` records it empties the list and sets `exec_trace_truncated` instead;
  - adds an entry to `history` with the token and everything else that is needed to undo the instruction. The comment on `MachineBase` says which keys of the entry the base class reads.
- `step_backward`, which takes the last entry of `history` back, exactly, and with it the last record of `exec_trace`.
- `_peek_word`, the word at an address or 0, for the instructions that the pipeline fetches and then drops.
- `provide_input`, for a system call that waits for the console.
- `get_state`, everything the page shows, `SimState` in `types.ts`. Its `isa` is the module's `id`.

The timing model and the cache model need no code. They get the records, and they read the tables.

## The TypeScript side

[`frontend/src/isa/types.ts`](../../frontend/src/isa/types.ts) has the interface `IsaModule`, again with a comment on each member, and `frontend/src/isa/mips32/index.ts` is an example of one:

| Members | What |
|---|---|
| `id`, `name`, `table`, `registers`, `environment` | the generated data |
| `decode`, `rtl`, `formatName`, `stageUse` | what one instruction word is: its text and fields, what it does in one line, its format, and the pipeline stages that it uses |
| `figure` | the single-cycle datapath: a component that draws it, its control signals, and `activate`, which works out what they do for one instruction |
| `extraRegisters`, `panels` | the registers beside the PC, and tabs of the inspector for what only this machine has |
| `language` | how the editor colours a program, and how a comment and a label look |
| `examples`, `newFile` | programs; the first one is what a first visit shows |
| `sampleWords` | the words that the Convert page disassembles at first |
| `nothingPrinted`, `guides`, `questions`, `differences` | texts of the console and of the Learn page |

The pages get the module of the running machine with `useIsa()`, and find names, pointers and the reference with the helpers in [`frontend/src/isa/derive.ts`](../../frontend/src/isa/derive.ts). Three rules:

- A module does not import the store, because the store imports the modules. Its panels and its figure get what they show as props.
- The members are functions, not methods: the pages take them out of the module and call them without it.
- An id in `panels`, `guides`, `examples` or `differences.anchor` can be part of a link, so it does not change later.

## Adding one

1. Write the three TOML files and run `python tools/gen_isa.py`.
2. Write the Python code and register it. The simulator in the page gets `backend/isa/<id>/` along with the rest of the core.
3. Write the TypeScript code and register it.
4. Add test programs to `conformance/<id>/`, whose expected output comes from another simulator, and record their traces in the format of [`trace-v1.md`](trace-v1.md).

`python tools/check_platform.py` must still find nothing. It searches the shared code for the registers, mnemonics, addresses and system calls of every instruction set in `isa/`, for other numbers that look like an address or an instruction, and for the set's id, and CI runs it. What has to stay is listed in the script with a reason. It is a guard and not a proof: a text search cannot see every way to depend on a machine.

## What does not fit yet

A second module will need these to change:

- **The app has no way to choose.** A `Session` can be made with any module, but no request names one, and the pages have no menu for it. New programs and the pages before the first state use MIPS32.
- **Traces.** Version 1 has room for the register files of MIPS32 and for register numbers up to 31, so it cannot hold the CSRs of RISC-V. The tools that record and compare traces look only in `conformance/mips32/`.
- **The state.** `SimState` requires `hi` and `lo`, has `fpu` and `cp0`, and `last_change` names the register files of MIPS32. So do the `bit_fields` of an assembled word, which no page reads.
- **The exception vector** is a constant in `environment.toml`. RISC-V holds it in a register, `mtvec`.
- **Words of 32 bits.** Instructions have one size, 4 bytes, so there is no compressed code, and registers are shown with 8 hex digits.
- **Byte order.** Memory is shown as little-endian, whatever `byte_order` says.
- **Learn.** The page has one list of differences from one other simulator.
