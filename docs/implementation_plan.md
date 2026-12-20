# MIPS32 Interactive Simulator: Complete Implementation Plan

- **Document type:** Delivery and implementation plan
- **Status:** Historical record of Sprints 1–6; not maintained
- **Version:** 2.0.0
- **Last updated:** 2026-09-14
- **Requirements baseline:** [MIPS32 Interactive Simulator Specification](requirements_specifications.md)

> This is the plan the first six sprints followed. Tasks were ticked as each sprint closed, and several did not survive: the frontend rebuild replaced the React Flow datapath canvas and the profiler charts, the clock-stepped engine in `backend/mips_pipeline.py` was never finished and has been removed, and the virtual file system does not keep written data yet. The [README](../README.md) describes what the app does today.

## 1. Purpose

This document translates the massive product specification into six dependency-gated development sprints. Each sprint delivers a testable, vertical slice of the application.

1. **Sprint 1:** Advanced Execution Architecture & Multi-file Assembler.
2. **Sprint 2:** Memory Hierarchy, Caching, and Coprocessors (FPU, System).
3. **Sprint 3:** The IDE, Time-Travel Debugger, and Global UI Shell.
4. **Sprint 4:** Microarchitecture, Pipeline, and React Flow Hardware Visualization.
5. **Sprint 5:** Profiler, Metrics, MMIO, and Polish.
6. **Sprint 6:** WebSockets, Debugging, and Visualizations.

## 2. Planning Principles

### IP-001 Requirement-driven delivery
Every task MUST reference requirement IDs from the product specification. 

### IP-002 Vertical validation
Each sprint MUST end with an executable validation.

### IP-003 Bounded-by-default behavior
No sprint may introduce unbounded history buffers, unlimited execution times, or unbounded memory allocations.

## 3. Shared Definition Of Done
A story is complete only when:
- Backend and Frontend unit tests pass.
- Public errors contain no sensitive implementation details.
- Performance behavior (CPI, caching algorithms) matches verified architectural models.
- UI components are accessible and responsive.

---

## 4. Sprint 1: Advanced Execution Architecture & Assembler

### 4.1 Epic: The Macro Assembler [Req: AD-001 to AD-004]
* **[x] Task S1-E1-T1: Multi-file & Linker Support**
  * *File:* `backend/mips_assembler.py`
  * *Action:* Refactor `assemble` to accept a list of file payloads. Implement a global symbol table resolving `.globl` and `.extern` across files.
* **[x] Task S1-E1-T2: Macro Engine Implementation**
  * *File:* `backend/mips_preprocessor.py` (New)
  * *Action:* Implement a pre-pass that parses `%macro name(args)` and `%end_macro`, performing text substitution before Pass 1.

### 4.2 Epic: The Instruction-Accurate Core [Req: EX-001, EX-002]
* **[x] Task S1-E2-T1: Refactoring the Execution Loop**
  * *File:* `backend/mips_simulator.py`
  * *Action:* Decouple fetch, decode, and execute logic into modular methods to prepare for pipelining. Implement an execution generator `yield_state()` for WebSocket streaming.

---

## 5. Sprint 2: Memory Hierarchy, Cache, & Coprocessors

### 5.1 Epic: Configurable Cache Simulator [Req: MC-001 to MC-004]
* **[x] Task S2-E1-T1: Cache Data Structures**
  * *File:* `backend/cache_simulator.py` (New)
  * *Action:* Build classes `CacheLine`, `CacheSet`, `CacheLevel`. Implement `read(addr)` and `write(addr)` returning `Hit/Miss/Evict` and the latencies.
* **[x] Task S2-E1-T2: Replacement & Write Policies**
  * *File:* `backend/cache_simulator.py`
  * *Action:* Implement LRU, FIFO, and Random eviction algorithms. Implement Write-Through vs Write-Back logic (dirty bit tracking).

### 5.2 Epic: Coprocessor 0 & 1 [Req: EX-003, EX-004]
* **[x] Task S2-E2-T1: FPU Registers & Arithmetic**
  * *File:* `backend/mips_fpu.py` (New)
  * *Action:* Implement `$f0-$f31`. Implement IEEE-754 arithmetic (`add.s`, `sub.d`) handling NaN, Infinity, and denormals gracefully via Python's `struct` and `math` libraries.
* **[x] Task S2-E2-T2: Exception Routing**
  * *File:* `backend/mips_coproc0.py` (New)
  * *Action:* Implement `Cause`, `Status`, `EPC`. Catch Python `ZeroDivisionError` or MMU `UnalignedAccessError`, populate `Cause`, and set `PC = 0x80000180`.

---

## 6. Sprint 3: The IDE, Time-Travel Debugger, and Global UI

### 6.1 Epic: The 4-Mode Shell & Editor [Req: UI-1, ID-001]
* **[x] Task S3-E1-T1: Global Header & Zustand Router**
  * *File:* `frontend/src/components/Shell.tsx`
  * *Action:* Implement Tailwind-styled top navigation. Use Zustand to switch rendering between Simulator, Datapath, Memory, and Profiler modes.
* **[x] Task S3-E1-T2: Monaco Integration & Tooltips**
  * *File:* `frontend/src/components/Editor.tsx`
  * *Action:* Register the `mips` language. Feed the Disassembler's bit-field metadata into Monaco's `hoverProvider` to show instruction breakdowns on hover.

### 6.2 Epic: Time-Travel & Debugging [Req: PG-003, ID-003]
* **[x] Task S3-E2-T1: State History Buffer**
  * *File:* `backend/mips_simulator.py`
  * *Action:* Create a fixed-size `collections.deque`. On each cycle, append a delta of changed registers and memory addresses.
* **[x] Task S3-E2-T2: Stepping Controls**
  * *File:* `frontend/src/components/ExecutionControls.tsx`
  * *Action:* Implement `Play`, `Pause`, `Step Over`, `Step Into`, and `Step Back`. Bind WebSockets to trigger history popping on `Step Back`.

---

## 7. Sprint 4: Microarchitecture & React Flow Visualizer

### 7.1 Epic: The Cycle-Accurate Engine [Req: MV-002, MV-003]
* **[x] Task S4-E1-T1: 5-Stage Pipeline Modeling**
  * *File:* `backend/mips_pipeline.py` (New)
  * *Action:* Implement latches `IF_ID`, `ID_EX`, `EX_MEM`, `MEM_WB`. Simulate one clock tick moving instructions across latches.
* **[x] Task S4-E1-T2: Hazard Unit & Branch Predictor**
  * *File:* `backend/mips_pipeline.py`
  * *Action:* Detect `ID_EX.MemRead` matching `IF_ID.rs/rt` for stalls. Implement static/dynamic branch prediction tables and flush logic on mispredict.

### 7.2 Epic: Datapath React Flow Canvas [Req: MV-001]
* **[x] Task S4-E2-T1: Blueprint Nodes & Edges**
  * *File:* `frontend/src/components/DatapathCanvas.tsx`
  * *Action:* Use React Flow to layout ALU, Registers, MUXes, and Memory. Define explicit SVG edges for Data and Control signals.
* **[x] Task S4-E2-T2: Live Signal Animation**
  * *File:* `frontend/src/hooks/useSignalAnimator.ts`
  * *Action:* Subscribe to WebSocket pipeline state. If `RegWrite` is 1, apply CSS marching-ants animation to the Writeback wire path.

---

## 8. Sprint 5: Profiler, MMIO, and Polish

### 8.1 Epic: Performance Profiler Mode [Req: PM-001 to PM-003]
* **[x] Task S5-E1-T1: Chart.js Metrics Dashboard**
  * *File:* `frontend/src/components/Profiler.tsx`
  * *Action:* Render pie charts for Hazard breakdowns (Data vs Control), Line charts for Cache Hit Rates over time, and a KPI block for overall CPI.

### 8.2 Epic: Virtual File System & MMIO [Req: EX-005, EX-006]
* **[x] Task S5-E2-T1: Keyboard & Terminal MMIO**
  * *File:* `backend/mips_mmu.py`, `frontend/src/components/Terminal.tsx`
  * *Action:* Map frontend terminal keystrokes to WebSocket events, writing to `0xFFFF0000`. Trigger hardware interrupt in Coprocessor 0.
* **[x] Task S5-E2-T2: Virtual File System Sandbox**
  * *File:* `backend/vfs.py`
  * *Action:* Intercept syscalls 13-16. Route read/write requests to a Python dictionary representing virtual file descriptors.

---

## 9. Sprint 6: WebSockets, Debugging, and Visualizations

### 9.1 Epic: Real-Time Networking [Req: NW-001]
* **[x] Task S6-E1-T1: WebSocket Backend Stream**
  * *File:* `backend/app.py`
  * *Action:* Integrate `Flask-SocketIO`. Wrap the existing `yield_state()` generator in an asynchronous event emitter that streams pipeline and simulator state payloads continuously.
* **[x] Task S6-E1-T2: Zustand WebSocket Client**
  * *File:* `frontend/src/store/useUIStore.ts`
  * *Action:* Integrate `socket.io-client`. Establish connection on mount and listen for `state_update` events, patching the global UI state in real-time without HTTP polling.

### 9.2 Epic: Advanced Debugging [Req: DB-001, DB-002]
* **[x] Task S6-E2-T1: Breakpoints & Watchpoints Backend**
  * *File:* `backend/mips_simulator.py`
  * *Action:* Add `self.breakpoints: set[int]` and `self.watchpoints: set[int]`. Modify the fetch/execute cycle to pause if `pc in breakpoints` or if a memory/register write targets a watchpoint.
* **[x] Task S6-E2-T2: Editor Gutter Integration**
  * *File:* `frontend/src/components/Editor.tsx`
  * *Action:* Hook into Monaco Editor's glyph margin API. Allow users to click the margin to place red breakpoint dots. Map lines to PC addresses and sync to the backend API.

### 9.3 Epic: Advanced Visualizations & Content [Req: UI-002, ED-001]
* **[x] Task S6-E3-T1: Program Counter (PC) Visualizer**
  * *File:* `frontend/src/components/PCVisualizer.tsx` (New)
  * *Action:* Create a dedicated mini-timeline or graphical widget (perhaps pinned near the Execution Controls). It should display the current PC, the next predicted PC (from the Branch Predictor), and visually highlight jumps and branch targets in real-time.
* **[x] Task S6-E3-T2: Stack Frame Visualizer**
  * *File:* `frontend/src/components/StackView.tsx` (New)
  * *Action:* Create a dedicated visualization for the stack. Visually render the bounds between `$sp` and `$fp`, highlighting newly pushed/popped words during execution.
* **[x] Task S6-E3-T3: Examples Library & Code Export**
  * *File:* `frontend/src/components/ExamplesMenu.tsx`, `frontend/src/utils/export.ts`
  * *Action:* Hardcode 3-5 classic MIPS algorithms (Factorial, Bubble Sort). Implement a utility to generate Blob URLs for downloading compiled `.hex` and `.bin` machine code payloads.
