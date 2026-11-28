# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Self-learners on the open web who are learning computer architecture and MIPS32 assembly. They are not tied to one course or instructor. Some are doing coursework that uses MIPS, but they work through it on their own. The product has to teach without a teacher in the room.

The main job: write a small MIPS program, run it, and understand exactly what each instruction did to the registers, memory, stack and, at deeper levels, the pipeline and cache.

Instructors and curators appear in `docs/requirements_specifications.md` as personas but are not a confirmed primary audience.

## Product Purpose

A web-based MIPS32 workbench that makes processor behaviour visible. A learner can:

- assemble source to machine code and disassemble words back to assembly;
- run programs step by step, or cycle by cycle in the pipelined engine;
- see registers, memory, the stack, the datapath, the cache and performance metrics change as the program runs.

The aim is to close the gap between the theory taught in computer organisation and what actually happens inside a processor (README, proposal).

Success (inferred from the docs, not separately confirmed): a learner can explain what an instruction did at the level of its bits, the registers and memory it touched, and, where relevant, its pipeline and cache effects, without outside help.

## Positioning

Taken from `docs/requirements_specifications.md` v2.0, not separately confirmed: it runs in the browser with nothing to install. Unlike ISA-level simulators such as MARS or SPIM, it shows the internal machine state rather than only the final register values:

- pipeline latches, hazards, forwarding and flushes;
- cache sets and ways;
- a bounded history buffer for stepping backward in time.

## Operating Context

- **Own laptop, working alone:** writing code, stepping through it and inspecting state, often while working on assignments. This is the main working scene.
- **Phone or tablet:** quick checks and reading examples on a small screen. The full workspace must still be usable there; dense views may reduce or reflow.
- Not designed around projection in lectures or presenting to graders. Neither was selected as a real usage situation.

## Capabilities and Constraints

Confirmed fixed:

- **MARS/SPIM compatible:** syscalls 1–17, assembler directives and pseudo-instruction expansion follow MARS/SPIM conventions.
- **Server-side simulator:** the Python/Flask backend assembles and simulates. The Next.js frontend is a client that uses REST for static operations and WebSockets (Flask-SocketIO) for live execution streams.
- **Free-tier hosting:** it must run on free student hosting. The proposal names Netlify (frontend) and Heroku (backend); the specific host is still open.

Capabilities in the codebase and spec (`README.md`, `docs/requirements_specifications.md`, `docs/implementation_plan.md`):

- Two-pass assembler with macros (`%macro` / `%end_macro`), multiple files (`.globl` / `.extern`) and pseudo-instruction expansion. Disassembler with bit-field metadata.
- Execution engines: fast (instruction-accurate), 5-stage pipelined (cycle-accurate) and reverse (time-travel, last 1,000 steps).
- Coprocessor 0 (exceptions, `Status` / `Cause` / `EPC` / `BadVAddr`) and Coprocessor 1 (32 single-precision registers).
- Memory-mapped I/O at `0xFFFF0000` and a sandboxed virtual file system for file syscalls.
- Configurable L1 cache simulator (size, block size, associativity, write policy), breakpoints and data watchpoints.
- Workspace modes: IDE/debugger, datapath, memory/cache, profiler, and assembler/disassembler conversion.
- Safety: bounded execution (timeout and instruction limit) and payload size limits.

Terminology: GPR, FPU (Coprocessor 1), CP0, PC, HI/LO, IF/ID/EX/MEM/WB, latch, stall, flush, forwarding, pseudo-instruction, syscall.

Open:

- The product name. "MIPS Studio" is the working name in `docs/prelim_ui_ux_spec.md` and the current header, but it is not a fixed commitment.
- Whether a light theme ships. The proposal lists a dark/light toggle; it is not confirmed.
- The deployment host within the free-tier constraint.

## Evidence on Hand

- Product and requirements documents:
  - `README.md`
  - `Project Proposal_ Interactive MIPS Assembly Converter and Simulator.md`
  - `docs/requirements_specifications.md` (v2.0)
  - `docs/updated_informal_requirements.md`
  - `docs/prelim_ui_ux_spec.md`
  - `docs/implementation_plan.md`
  - the sprint context files in `docs/`
- Sample programs and tests: `backend/tests/mips1.asm`, `backend/tests/mips2.asm` and the pytest suites in `backend/tests/`.
- Hardcoded example programs in `frontend/src/components/ExamplesMenu.tsx`.
- None of the following exist; future work must not invent them: user research, testimonials, usage numbers, adoption claims, or a public deployment.

## Product Principles

1. **Show the mechanism, not just the result.** Every value a learner sees should be traceable to the bits, wires or memory that produced it.
2. **Teach without a teacher.** Learners work alone, so explanations, worked examples and error guidance live inside the product, at the point of need.
3. **Stay faithful to the conventions learners meet elsewhere.** MARS/SPIM-compatible behaviour means what they learn here carries over to textbooks and other tools.
4. **Laptop first, never laptop only.** The full workspace is built for a desk; reading examples and quick checks must work on a phone or tablet.
5. **Cheap to run.** Everything must fit free-tier hosting with bounded execution.
