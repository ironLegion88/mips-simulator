<div align="center">

# Opcodile

**Write, run and look inside MIPS32 programs: the datapath, the pipeline, memory and caches, one step at a time.**

[![CI](https://github.com/ironLegion88/opcodile/actions/workflows/ci.yml/badge.svg)](https://github.com/ironLegion88/opcodile/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python](https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/flask-3.1-000000?logo=flask&logoColor=white)
![Next.js](https://img.shields.io/badge/next.js-15-000000?logo=nextdotjs&logoColor=white)
![TypeScript](https://img.shields.io/badge/typescript-5-3178C6?logo=typescript&logoColor=white)

<br>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/workbench-dark.png">
  <img alt="Opcodile paused inside a recursive factorial: the editor with a breakpoint, the current instruction spelled out, the single-cycle datapath and the register file" src="docs/images/workbench-light.png">
</picture>

</div>

## Why Opcodile?

Most MIPS simulators show you the registers after an instruction runs. Opcodile shows you *why* they changed: which wires of the datapath carried the instruction, which pipeline stage stalled and for how long, which cache access missed. You can step backward, change forwarding or the branch predictor, and watch the same program play out again.

It's a web app built for people learning computer architecture on their own. The simulator is written in Python and runs inside the page, so there is no server to set up and nothing you write leaves your browser; a Next.js frontend draws what happened.

## Features

### Write and run

- A Monaco editor with MIPS syntax highlighting, hover help for instructions, and breakpoints in the gutter (F9)
- Run or continue (F5), step (F10) and step back (Shift+F10), with up to 1,000 steps of exact undo
- The instruction at the PC, spelled out in register-transfer form: `$t0 ← ($a0 < 2) ? 1 : 0`
- Inspector tabs for registers (hex, signed, unsigned), the stack, data memory, the console, the FPU and CP0
- A console for program output and input (integers, floats, doubles, strings and characters)

### Look inside

- **Datapath:** the single-cycle datapath, with the wires the current instruction uses drawn in black, asserted control lines in blue, and a table of control signals
- **Pipeline:** a five-stage (IF ID EX MEM WB) diagram showing stalls, forwarding and flushed instructions, with a slider to look at any of its cycles, forwarding on or off, four branch predictors (always not taken, always taken, 1-bit, 2-bit), branches resolved in ID, EX or MEM, and multiplications and divisions as slow as you like
- **Memory:** the address space by region (text, data, heap, stack, kernel, memory-mapped I/O), words decoded as instructions, and L1 instruction and data cache sets with hit/miss statistics, a miss penalty, and LRU, FIFO or random replacement
- **Profile:** cycles, CPI, stalls, flushes, cycles lost to cache misses and slow instructions, branch prediction accuracy and cache hit rates for the run

<img alt="The Datapath view: the single-cycle datapath for a taken bgtz with its control signals, above a five-stage pipeline diagram showing a load-use stall and a flushed instruction" src="docs/images/datapath.png">

### Convert and learn

- **Convert:** assemble or disassemble, view words in hex, binary or decimal, read any word bit by bit, and export `.s`, `.hex` or `.bin`
- **Learn:** eight example programs (procedures and the stack, console I/O, memory and caches, pipeline hazards, floating point), each opening in the editor with breakpoints where the interesting thing happens, plus short guides, a searchable instruction reference, a syscall table and answers to common questions
- Light and dark themes, a layout that reflows for phones, and shareable deep links such as `/?example=factorial&step=22&input=5&tab=stack`

<img alt="The Convert view: assembly on the left, machine code with pseudo-instruction markers on the right, and the selected word broken into opcode, rs, rt and immediate fields" src="docs/images/convert.png">

## What the simulator supports

<details>
<summary><b>ISA, directives, syscalls and timing model</b></summary>

<br>

| Area | Support |
| :--- | :--- |
| Integer instructions | MIPS32 arithmetic, logic, shifts, `mult`/`div` with HI/LO, byte/half/word loads and stores, branches (including `bltzal`/`bgezal`), `j`/`jal`/`jr`/`jalr`, `mul`, and `clz`/`clo` |
| Floating point (COP1) | Single and double `add`/`sub`/`mul`/`div`, `abs`/`mov`/`neg`, `c.eq`/`c.lt`/`c.le`, `cvt`, `mfc1`/`mtc1`, `bc1t`/`bc1f`, `lwc1`/`swc1`/`ldc1`/`sdc1` |
| System (CP0) | Status, Cause, EPC, BadVAddr, Count and Compare; `mfc0`/`mtc0`/`eret`; an exception records Cause, EPC and BadVAddr and, with no handler at `0x80000180`, stops the program with a `Runtime exception at …` message, as MARS does |
| Pseudo-instructions | **Branches:** `b` `beqz` `bnez`; `blt` `bgt` `ble` `bge` and the unsigned `bltu` `bgtu` `bleu` `bgeu`, comparing with a register or a constant, as `beq` and `bne` also can. **Arithmetic and logic:** `move` `clear` `nop` `li` `la` `neg` `negu` `not` `abs` `subi` `subiu` `mulu` `rol` `ror`; three-operand `div` `divu` `rem` `remu`, which run `break` on a zero divisor; `seq` `sne` `sge` `sgeu` `sgt` `sgtu` `sle` `sleu`; and a constant in place of the last register of `add` `addu` `sub` `subu` `mul` `and` `or` `xor`, or wider than 16 bits in `addi` `addiu` `andi` `ori` `xori`. **Floating point:** `l.s` `s.s` `l.d` `s.d` `li.s` `li.d` |
| Operands | Loads, stores and `la` take `offset($reg)`, `($reg)`, a label, `label+N`, `label($reg)` or a constant address. Character literals such as `'a'` and `'\n'` work wherever an integer does |
| Directives | `.data` `.text` `.globl` `.extern` `.word` `.half` `.byte` `.space` `.ascii` `.asciiz` `.align` `.float` `.double` (`.data` may be followed by the address where data continues; a `.word` may name a label, storing its address; and any value may be repeated as `value:count`, as in `.word 0:100`), and `.eqv NAME value`, which substitutes value for NAME on later lines as in MARS |
| Macros | `%macro name(args)` … `%end_macro`; multi-file assembly through the API |
| Syscalls | 1–17 in the MARS/SPIM numbering: print and read for int, float, double, string and char; `sbrk`; `exit` and `exit2`. File `open`/`read`/`write`/`close` follow MARS's descriptor rules on in-memory files that last until the program is loaded again; descriptor 0 reads the console and 1 and 2 print to it |
| Memory map | MARS's: 4 MiB each for text, data, stack and the kernel segments, and the memory-mapped I/O page at `0xFFFF0000`; any other access, or one to the text segment, is an address error. No device is attached to the I/O page yet, so it reads as plain memory |
| Timing model | Trace-driven, in-order five-stage pipeline; forwarding on or off; branches resolved in ID, EX or MEM; the four predictors above; write-allocate L1 instruction and data caches with LRU, FIFO or random replacement; a miss penalty of 0 to 1000 cycles, and 1 to 100 cycles in EX for multiplications and divisions (by default a miss costs nothing and every instruction spends one cycle in EX) |

Most programs written for MARS 4.5 assemble and run unchanged. The pseudo-instructions MARS also has expand to the same machine words, so addresses line up too; execution starts at `main` when it is declared `.globl`, as with MARS's start-at-main setting; exceptions stop the program with MARS's messages; and `read_string`, `print_float` and `print_double` store and print exactly as MARS does. The backend tests run [23 complete programs](backend/tests/mars_programs/) and compare their output with MARS's. What is missing is mostly less common instructions, such as the unaligned `lwl`, `lwr`, `swl`, `swr` and `ulw` and the overflow-checking `mulo`. As in MARS's default mode, branch delay slots are not simulated, so `jal` links to PC + 4.

</details>

### Differences from MARS

Three things differ from MARS 4.5 on purpose. The app says so where each one comes up, and the Learn page lists them.

| When | Opcodile | MARS 4.5 | Why |
| :--- | :--- | :--- | :--- |
| Console input cannot be read, such as `12abc` for an integer | says what is wrong and asks again | stops the program with a runtime exception | a typing slip should not cost the run |
| `cvt.w.s` and `cvt.w.d` | round to nearest, ties to even: 2.5 gives 2, 3.5 gives 4; NaN and values that do not fit give 2147483647 | cut the fraction off: 3.5 gives 3; NaN gives 0 and values that do not fit give the nearest limit | MIPS32 processors start in round-to-nearest mode, and `cvt.w` follows the mode |
| Count (CP0 register `$9`) | goes up by 1 for each instruction | does not exist; `mfc0` reads 0 | MIPS32 has it, and a program can use it to measure itself |

## Quick start

You need Node.js 20.6 or later (tested with Node 22).

```bash
git clone https://github.com/ironLegion88/opcodile.git
cd opcodile/frontend
npm install
npm run dev                                # serves http://localhost:3000
```

Open <http://localhost:3000>, pick an example from **Learn**, and press F5. The simulator takes a few seconds to start; the editor works meanwhile. After changing the Python code in `backend/`, run `npm run engine` and reload the page.

### As a static site

```bash
# From frontend/
npm run build                              # writes the whole app to out/, as plain files
npm start                                  # serves out/ at http://localhost:3000 (needs Node.js 22.19 or later)
```

`out/` needs no server of its own: any static host will do, at the root of a domain, if it serves `/datapath` from `datapath.html` and sends the headers in [`frontend/public/_headers`](frontend/public/_headers), a file that Cloudflare and Netlify read. `npm start` runs Cloudflare's local server, set up by [`frontend/wrangler.jsonc`](frontend/wrangler.jsonc), so the headers and addresses are those of a real host.

### With the Flask backend

The same simulator also runs as a local server with a REST and Socket.IO API, which is faster for long programs and easier to debug. You need Python 3.9 or later (tested with 3.13).

```bash
# From the repo root
python -m venv backend/venv
source backend/venv/bin/activate          # Windows: backend\venv\Scripts\activate
pip install -r backend/requirements.txt
python -m backend.app                      # serves http://127.0.0.1:5001

# In a second terminal, from frontend/
npm run dev:http                           # the app, using that server
```

`NEXT_PUBLIC_ENGINE=http` makes `npm run build` use the server too; its address then has to be in the `connect-src` of `frontend/public/_headers`, for `http:` and `ws:`. The app looks for it at `http://127.0.0.1:5001` unless you set `NEXT_PUBLIC_API_URL`. The server accepts requests from `localhost:3000` and `127.0.0.1:3000`; change `ORIGINS` in `backend/app.py` to serve the app from elsewhere. It holds one machine, which every page that uses it shares.

## How it works

```mermaid
flowchart LR
  UI["Next.js app<br/>Code · Datapath · Memory<br/>Profile · Convert · Learn"] --> Store["zustand store"]
  Store --> Engine["Engine interface<br/>frontend/src/lib/engine/"]
  Engine --> Worker["Web Worker<br/>Python in WebAssembly (Pyodide)"]
  Engine -. "npm run dev:http" .-> Flask["Flask API<br/>backend/app.py"]
  Worker --> Session["Session: requests and runs<br/>backend/session.py"]
  Flask --> Session
  Session --> Asm["Preprocessor<br/>+ assembler"]
  Session --> Dis["Disassembler"]
  Session --> Sim["Functional simulator<br/>memory · FPU · CP0 · file system"]
  Sim --> Timing["Timing model<br/>pipeline + L1 caches"]
```

The assembler, disassembler and simulator are written from scratch in Python. Every instruction is described once, in [`isa/mips32/instructions.toml`](isa/mips32/instructions.toml): its encoding, operands, the registers it reads and writes, how the datapath figure routes it, and its reference text. [`tools/gen_isa.py`](tools/gen_isa.py) turns that file into Python and TypeScript tables, which the assembler, disassembler, simulator, timing model and the browser's decoder all read, and each instruction's behaviour is one function in [`backend/isa/mips32/semantics.py`](backend/isa/mips32/semantics.py). The registers, the memory map, the exceptions and the syscalls are described beside it, in [`registers.toml`](isa/mips32/registers.toml) and [`environment.toml`](isa/mips32/environment.toml), and the Python code reads them from the same generated tables. The simulator executes each instruction, records an undo delta so stepping backward is exact, and passes a record of everything it did to the timing model. A program's records can also be saved as a [trace](docs/spec/trace-v1.md), which the timing model can replay on its own and which can be compared with another engine's. The timing model works out stage occupancy, hazards, branch prediction and cache behaviour from that trace. When you change the timing configuration, the instructions already executed are replayed through the new model. During a run, the page gets about 20 updates a second.

## Project layout

```text
isa/mips32/               instructions.toml, the instruction table; registers.toml; environment.toml, the memory map, exceptions and syscalls; generated table.json and golden.json
tools/                    gen_isa.py generates the tables that the code reads from them; check_platform.py finds what belongs to one instruction set in the code that all share; traces.py records and compares traces; session_script.py prints the answer to every kind of request
conformance/mips32/       programs for every documented machine choice, and reference traces of all test programs
backend/
  isa/                    base.py, what an instruction set must provide; bit-field helpers
  isa/mips32/             the code of MIPS32:
    _table.py             generated from isa/mips32/
    preprocessor.py       macros and multi-file merge
    assembler.py          labels, directives and encoding; dialect.py has the pseudo-instructions and number formats
    disassembler.py       machine code back to assembly
    machine.py            functional simulator and step-back history; fpu.py, coproc0.py and console.py are parts of it
    semantics.py          one function per instruction
  app.py                  Flask REST + Socket.IO API, a thin layer over session.py
  session.py              one user's machine: checks and answers requests, runs programs in slices
  machine.py              the run loop, breakpoints and console that every instruction set's machine has
  timing_model.py         pipeline and cache timing
  cache_simulator.py      cache levels used by the timing model
  trace.py  tracer.py     execution traces: read, write, check, compare; run a program and record one
  vfs.py                  the files that a program's syscalls open, in memory
  tests/                  pytest suite; mars_programs/ holds whole programs checked against MARS
frontend/src/
  isa/                    what the pages need to know of an instruction set, and helpers that read it
    mips32/               MIPS32: generated table, decoder, datapath figure, register panels, editor language, examples, texts of Learn
  app/                    routes: / (Code), datapath, memory, profile, convert, learn
  components/             editor, inspector, pipeline figure, app shell
  lib/                    engine/ (the interface to the simulator; in a Web Worker or over HTTP), store, number formats
frontend/tests/unit/      unit tests of lib/ and isa/ (Vitest)
frontend/tests/pages/     tests of the built pages in Chrome (Playwright, axe), with reference pictures
frontend/public/_headers  the headers of the built site, with its content security policy
docs/                     specifications, design notes and screenshots; spec/trace-v1.md is the trace format, spec/isa-module-v1.md what an instruction set provides
```

## Testing

CI ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs these checks on every pull request and on every push to `main` and `develop`:

```bash
# Backend, from the repo root with the venv active
python tools/gen_isa.py --check     # the generated tables match the TOML files
python tools/check_platform.py      # the code that all instruction sets share names nothing of MIPS32
python -m pytest backend/tests

# Frontend, from frontend/
npm ci
npx tsc --noEmit                    # type-check
npm test                            # unit tests: store, decoder, datapath model, number formats
npx tsc -p scripts/tsconfig.engine.json && node .engine-check/scripts/check-http-engine.js   # client vs live servers
node scripts/copy-engine.mjs && node scripts/check-core.mjs   # the core in Pyodide vs the reference traces and CPython
npx tsc -p scripts/tsconfig.engine-web.json && node scripts/check-browser-engine.mjs   # the browser engine, in Chrome
npm run lint
npm run build                       # fails on type or lint errors too
node --no-warnings scripts/check-site.mjs   # the built site, in Chrome: every example against CPython
npm run test:pages                  # its pages, in Chrome: keyboard use, axe's accessibility rules, texts, appearance (on Linux)
```

Besides unit tests, the backend suite runs the complete programs in [`backend/tests/mars_programs/`](backend/tests/mars_programs/) (strings, arithmetic, sorting and searching, recursion, procedures and the stack, jump tables, linked data, bit operations and console input) and checks that each prints exactly what MARS 4.5 printed for it. To add a program, put `NN_name.asm` (and `NN_name.in` if it reads input) in that folder and capture its output with `python backend/tests/mars_programs/regenerate.py path/to/Mars4_5.jar NN_name`, then record its trace as below.

These programs, and the smaller ones in [`conformance/mips32/programs/`](conformance/mips32/), have reference traces in [`conformance/mips32/traces/`](conformance/mips32/traces/), which say what every executed instruction did, in the format of [`docs/spec/trace-v1.md`](docs/spec/trace-v1.md). The suite compares each run with its trace and names the first instruction that differs, so no change to what the simulator does goes unnoticed. When a change is intended, rewrite the traces and commit them with it:

```bash
python tools/traces.py check                    # what the tests check, with every difference listed
python tools/traces.py update                   # rewrite the traces that differ
python tools/traces.py run program.asm          # the trace of any program
python tools/traces.py diff one.jsonl two.jsonl # where two traces part
```

To add an instruction, add an entry to `isa/mips32/instructions.toml`, run `python tools/gen_isa.py`, and write its function in `backend/isa/mips32/semantics.py`; the assembler, disassembler, timing model, the browser's decoder and the Learn page's reference read it from the generated tables. `clz` and `clo` were added this way. CI fails if a generated file is out of date, and both decoders are checked against `isa/mips32/golden.json`, one word per instruction. A separate CI job assembles one line per instruction with GNU binutils for MIPS (`python tools/check_gnu_encodings.py`, which needs `binutils-mips-linux-gnu`) and checks that every word matches, apart from `clz` and `clo`, whose rt field GNU as fills with rd where MARS leaves it 0.

An instruction set is a module, and MIPS32 is the only one so far. [`docs/spec/isa-module-v1.md`](docs/spec/isa-module-v1.md) says what one provides, with a small part of RV32I as the example.

## Roadmap

Ideas being explored, roughly in order:

- A public copy, to use without installing anything
- Map lines of C to the MIPS they compile to
- More pipeline, hazard and cache policies to compare side by side
- Guided challenges and progress tracking for self-study, in a section called Opcade
- More instruction sets on the same views, starting with RISC-V (RV32I)
- A Rust core compiled to WebAssembly, for longer programs
- RTL (Verilog/VHDL) and FPGA back ends, checked instruction by instruction against the software model

## Contributing

Issues and pull requests are welcome. Branch off `develop`, keep commits small and in [Conventional Commits](https://www.conventionalcommits.org/) style, make sure the tests pass, and open the pull request against `develop`.

## Acknowledgements

- The datapath and pipeline figures follow the conventions of Patterson and Hennessy's *Computer Organization and Design*.
- Syscall numbering and behaviour follow [MARS](https://dpetersanderson.github.io/) and SPIM.
- Built with [Pyodide](https://pyodide.org/), [Monaco Editor](https://microsoft.github.io/monaco-editor/), [Next.js](https://nextjs.org/), [Flask](https://flask.palletsprojects.com/) and [Flask-SocketIO](https://flask-socketio.readthedocs.io/).
- Set in [Atkinson Hyperlegible](https://www.brailleinstitute.org/freefont/) (Braille Institute) and [Source Serif 4](https://github.com/adobe-fonts/source-serif) (Adobe), both under the SIL Open Font License.

## License

The code is under the [MIT licence](LICENSE), © 2025–2026 Sarthak Rathi. The learning content (the guides, examples and reference text on the Learn page) is under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The software and fonts that a built copy contains are listed in [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md), with their licences.
