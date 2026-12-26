# Retirement trace format, version 1

A trace says what every executed instruction of a program did to the machine. Two engines that run the same program produce traces that can be compared line by line, and the first line that differs is where they disagree. The simulator, the pipeline and cache model, and any later engine (another language, RTL, a board) can all meet at this format.

`backend/trace.py` reads, writes, checks and compares it.

## An example

This program reads a number, adds 3 and prints the sum. The person typed `four`, which was refused, and then `4`.

```asm
        .data
n:      .word 3
        .text
        .globl main
main:   lw    $t0, n
        li    $v0, 5
        syscall
        addu  $a0, $v0, $t0
        li    $v0, 1
        syscall
        li    $v0, 10
        syscall
```

```jsonl
{"image":{"data":"03000000","data_base":"0x10010000","entry":"0x00400000","text":["0x3c011001","0x8c280000","0x24020005","0x0000000c","0x00482021","0x24020001","0x0000000c","0x2402000a","0x0000000c"],"text_base":"0x00400000"},"input":["four","4"],"isa":"mips32","machine":{"byte_order":"little","delay_slots":false},"reset":{"brk":"0x10040000","cp0":[[12,"0x0000ff11"]],"gpr":[[28,"0x10008000"],[29,"0x7fffeffc"]]},"source":"add_input.asm","trace":"opcodile-retire","version":1}
{"gpr":[[1,"0x10010000"]],"insn":"0x3c011001","name":"lui","next_pc":"0x00400004","order":0,"pc":"0x00400000"}
{"gpr":[[8,"0x00000003"]],"insn":"0x8c280000","mem":{"addr":"0x10010000","data":"0x00000003","op":"r","size":4},"name":"lw","next_pc":"0x00400008","order":1,"pc":"0x00400004"}
{"gpr":[[2,"0x00000005"]],"insn":"0x24020005","name":"addiu","next_pc":"0x0040000c","order":2,"pc":"0x00400008"}
{"env":{"echo":"4\n","in":"4","rejected":["four"]},"gpr":[[2,"0x00000004"]],"insn":"0x0000000c","name":"syscall","next_pc":"0x00400010","order":3,"pc":"0x0040000c"}
{"gpr":[[4,"0x00000007"]],"insn":"0x00482021","name":"addu","next_pc":"0x00400014","order":4,"pc":"0x00400010"}
{"gpr":[[2,"0x00000001"]],"insn":"0x24020001","name":"addiu","next_pc":"0x00400018","order":5,"pc":"0x00400014"}
{"env":{"out":"7"},"insn":"0x0000000c","name":"syscall","next_pc":"0x0040001c","order":6,"pc":"0x00400018"}
{"gpr":[[2,"0x0000000a"]],"insn":"0x2402000a","name":"addiu","next_pc":"0x00400020","order":7,"pc":"0x0040001c"}
{"halt":"finished","insn":"0x0000000c","name":"syscall","next_pc":"0x00400020","order":8,"pc":"0x00400020"}
{"end":{"exit_code":0,"message":"Program exited via syscall 10.","records":9,"state":"finished"}}
```

## Lines

A trace is a UTF-8 text file in [JSON Lines](https://jsonlines.org/): one JSON object per line, lines ending in a line feed.

1. One **header** line.
2. One **record** line for each instruction executed, in order.
3. In a shortened trace, **checkpoint** lines in place of the later records.
4. One **end** line.

The rules for values are the same everywhere:

- Words and addresses are strings of `0x` and 8 lowercase hex digits.
- Runs of bytes are strings of lowercase hex digits, two per byte, in address order.
- A list of register writes is `[[number, value], ...]`, by ascending register number.
- An optional key with nothing to say is left out: no empty lists, no `false` for `taken`, no `null`. The keys of `image` are always there, so an empty program has `"text":[]`.
- A reader rejects a key it does not know, so that a misspelt or missing effect cannot pass as a match. Version 1 may gain optional keys, and a trace that uses one then needs a reader that knows it. A change to the meaning of an existing key makes version 2.

The canonical form of a line has its keys sorted and no spaces outside strings. In strings, `"` and `\` get a backslash; backspace, form feed, line feed, carriage return and tab are `\b`, `\f`, `\n`, `\r` and `\t`; every other character outside U+0020 to U+007E is `\u` and four lowercase hex digits, or two of those (a surrogate pair) beyond U+FFFF. In Python it is `json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)`. Stored traces and checksums use it; a reader accepts any JSON spelling.

### Header

The header holds all an engine needs to run the program itself. No assembler is involved.

| Key | Meaning |
|---|---|
| `trace`, `version` | `"opcodile-retire"` and `1` |
| `isa` | `"mips32"`. Instruction names come from [`isa/mips32/table.json`](../../isa/mips32/table.json) |
| `machine.byte_order` | `"little"` |
| `machine.delay_slots` | `false`: a branch or jump takes effect at once, and links hold PC + 4 |
| `image.text_base`, `image.text` | the address of the first instruction, and the words from there on |
| `image.data_base`, `image.data` | the address of the data segment, and its bytes |
| `image.entry` | the address of the first instruction to execute |
| `reset.gpr`, `reset.fpr`, `reset.cp0` | registers that do not start at 0. Everything else does, including HI, LO and the FP condition flag |
| `reset.brk` | where the heap starts: the address the first `sbrk` returns |
| `input` | optional: the lines typed at the console, without their line ends, in order |
| `source` | optional and informative: where the program came from |

### Record

| Key | Meaning |
|---|---|
| `order` | the record's index, from 0 without gaps |
| `pc`, `insn` | the instruction's address and word. `insn` is missing only when the fetch failed |
| `name` | informative: the instruction's name in the table. Missing when no entry matches the word |
| `next_pc` | the PC afterwards: `pc` + 4, the target of a branch or jump, the exception handler, or `pc` itself when the machine stopped there |
| `taken` | `true` when a branch, a jump or `eret` transferred control, even to `pc` + 4 |
| `gpr` | general registers written. `$zero` never appears |
| `hi`, `lo` | the value written to HI or LO |
| `fpr` | FP registers written, as raw words. A double is two entries, the low word in the even register |
| `fcc` | the value, `true` or `false`, written to the FP condition flag |
| `mem` | the load or store: `addr`, `size` in bytes (1, 2, 4 or 8), `op` (`"r"` or `"w"`) and `data` |
| `cp0` | Coprocessor 0 registers written, by the instruction or by the exception it raised. Count appears only when `mtc0` writes it, never for its own ticking |
| `trap` | `{"exc": n}`: the instruction raised the exception with code `n` |
| `env` | what a syscall exchanged with the outside, see below |
| `halt` | `"finished"` or `"error"`: the machine stopped with this instruction |

A write appears even when it leaves the value as it was. When one instruction writes a register twice, only the final value appears.

`mem.data` is the value moved, as an unsigned number of `size` bytes: `0x` and `2 × size` hex digits. For a signed load that is the value in memory; the extended one is in `gpr`. A load to `$zero` still has its `mem`. An access that raised an exception has none. `ldc1` and `sdc1` are one access of 8 bytes.

`env` has any of these keys:

| Key | Meaning |
|---|---|
| `out` | text the program printed. Each character stands for one byte, U+0000 to U+00FF |
| `in` | the input line the syscall accepted |
| `rejected` | input lines it refused before that one |
| `echo` | informative: text the console added to show what was typed. The program did not print it |
| `mem` | `[[address, bytes], ...]`: memory the syscall stored, block by block in the order stored |
| `brk` | the new end of the heap, after `sbrk` |

A syscall that waits for input has its one record when the input arrives. If the program is still waiting when the trace ends, the syscall has no record.

### End

`{"end": {...}}` has:

| Key | Meaning |
|---|---|
| `state` | `finished`; `error`, for an exception with no handler or another fatal error; `input_wait`, when the input ran out; or `paused`, when the run was cut short |
| `records` | how many instructions the trace covers |
| `exit_code` | optional: the exit code of a finished program |
| `message` | optional and informative: why the program stopped, in words |

When execution runs off the end of the program, no instruction executes, so only the end line shows it.

### Checkpoints

A long trace can be shortened: it keeps its first records and replaces the rest with checkpoints.

`{"checkpoint": {"records": 6000, "sha256": "..."}}` stands for all records up to number 5,999. The checksum is the SHA-256 of all records from number 0 on, each in canonical form without `name` and `env.echo` (and without `env` if that leaves it empty) and followed by a line feed. There is a checkpoint after every 1,000 replaced records and one after the last. A mismatch narrows a difference down to the records since the checkpoint before it, and two complete traces then show the exact one.

## Comparing two traces

Two traces match when all of this holds:

1. The headers are equal, apart from `source`.
2. Every record is equal, apart from `name` and `env.echo`.
3. The end lines are equal, apart from `message`.

Compare in that order and stop at the first difference: whatever follows is a consequence of it. A strict comparison, used for this simulator's own reference traces, includes `source`, `name`, `env.echo` and `message` too.

Timing is not part of a trace. Two engines may take different numbers of cycles and still match.

## What this machine does where MIPS32 leaves a choice

An engine has to follow this table to produce matching traces. The choices are those of [MARS 4.5](https://dpetersanderson.github.io/) unless the row says otherwise.

Each row names programs in [`conformance/mips32/programs/`](../../conformance/mips32/programs/) that show it. Their traces, and those of the longer programs in `backend/tests/mars_programs/`, are in [`conformance/mips32/traces/`](../../conformance/mips32/traces/). An engine that produces the same traces from their headers follows the table.

### Start and memory

| Case | Behaviour | Shown by |
|---|---|---|
| Entry point | a `main` declared `.globl`, otherwise the first instruction | `registers_at_start` |
| Reset | `$gp` = `0x10008000`, `$sp` = `0x7fffeffc`, Status = `0x0000ff11`, heap at `0x10040000`, all else 0 | `registers_at_start`, `heap` |
| Accessible memory | a load or store may start at `0x10000000` to `0x103fffff` (data and heap), `0x7fbffffd` to `0x7ffffffc` (stack), `0x90000000` to `0x903fffff` (kernel data) or `0xffff0000` to `0xfffffffe` (device page). Bytes never written read as 0. *MARS crashes* on the lowest three, `0x7fbffffd` to `0x7fbfffff` | `memory`, `memory_edges` |
| Text segments | `0x00400000` to `0x007fffff` and `0x80000000` to `0x803fffff` can be executed, but a load or store there raises an address error. So a program cannot modify itself | `exceptions_handled`, `error_store_address` |
| Any other address | address error, as is an address that is not a multiple of the access size | `exceptions_handled`, `memory_edges` |
| Device page | plain memory; no device is attached | `memory` |
| Fetch past the last instruction | inside a text segment the program finishes with exit code 0 | `end_of_program` |
| Fetch from anywhere else, or a misaligned PC | exception 4 with EPC and BadVAddr set to the PC. The program stops even if a handler is loaded | `error_misaligned_jump`, `error_fetch_outside_text`, `error_fetch_with_handler` |

### Integer instructions

| Case | Behaviour | Shown by |
|---|---|---|
| Overflow in `add`, `addi`, `sub` | exception 12; the destination keeps its value | `exceptions_handled`, `error_overflow` |
| `div`, `divu` by zero | no exception; HI and LO keep their values | `multiply_divide` |
| `div` of −2³¹ by −1 | LO = `0x80000000`, HI = 0 | `multiply_divide` |
| `mul` | also writes HI and LO, with the product as `mult` leaves it | `multiply_divide` |
| `jalr` with `rd` = `$zero` | jumps and drops the link | `branches` |
| `jalr` with `rd` = `rs` | writes the link first, so it jumps to PC + 4 | `branches` |
| `jr`, `jalr` to a misaligned address | the jump completes; the next fetch fails | `error_misaligned_jump` |
| `bltzal`, `bgezal` not taken | do not write `$ra` | `branches` |

### Decoding

| Case | Behaviour | Shown by |
|---|---|---|
| Fields that must be zero | ignored, apart from those in the next row | `ignored_fields` |
| `srl` with a non-zero `rs`, `srlv` with a non-zero `shamt`, `c.cond.fmt` with a non-zero `fd`, `bc1t` and `bc1f` with a non-zero `cc` or `nd` | exception 10. These are the words of `rotr`, `rotrv`, `bc1fl`, `bc1tl` and FP condition flags 1 to 7, which are not implemented, or of no instruction | `reserved_words` |
| `eret` | only the exact word `0x42000018`; otherwise exception 10 | `reserved_words` |
| `mfc0`, `mtc0` with a `sel` field | `sel` is ignored | `ignored_fields` |
| A word no instruction matches | exception 10 | `reserved_words`, `error_reserved_word` |

### Exceptions and Coprocessor 0

| Case | Behaviour | Shown by |
|---|---|---|
| Taking an exception | sets Cause.ExcCode, EPC to the instruction's own address and Status.EXL, and BadVAddr for an address error. Execution goes on at `0x80000180` if an instruction is loaded there; otherwise the machine stops, with the PC on the instruction | `exceptions_handled`, `error_break` |
| An exception while Status.EXL is set | handled the same way, so EPC is overwritten | `nested_exception` |
| `eret` | clears Status.EXL and jumps to EPC, whether or not EXL was set | `coprocessor0` |
| Registers that exist | BadVAddr 8, Count 9, Compare 11, Status 12, Cause 13, EPC 14, with every bit writable. Others read 0 and ignore writes | `coprocessor0` |
| Count | *not in MARS.* Goes up by 1 as each instruction starts, so `mfc0` sees its own tick. An instruction that raises an exception counts; a fetch that fails does not | `count` |
| Compare | *not in MARS.* Holds what is written; there is no timer interrupt, nor any other | `count` |

### Floating point

| Case | Behaviour | Shown by |
|---|---|---|
| Rounding | to nearest, ties to even; there is no FCSR to change it. Subnormal numbers are kept. No FP operation raises an exception | `float_arithmetic` |
| NaN results | arithmetic and conversions give `0x7fc00000` or `0x7ff8000000000000`. `abs`, `neg` and `mov` only touch the sign bit or copy, whatever the value | `float_arithmetic`, `float_convert` |
| `cvt.w` | *differs from MARS,* which truncates. Rounds to nearest, ties to even; NaN, infinities and values that do not fit give `0x7fffffff` | `float_to_integer` |
| Comparisons with NaN | `c.eq`, `c.lt` and `c.le` are false | `float_compare` |
| A double in an odd register | the machine stops with an error; no exception is recorded | `error_odd_double` |

### Syscalls

| Case | Behaviour | Shown by |
|---|---|---|
| Services | 1 to 17; any other number raises exception 8. *MARS has more,* from 30 up | `exceptions_handled`, `error_syscall` |
| Input the service cannot read | *differs from MARS,* which stops the program. It is refused and the service waits for another line | `input_refused` |
| Numbers typed | what Java's `Integer.parseInt` and `Double.parseDouble` accept, after dropping characters up to U+0020 at both ends. So an integer may use the digits of any script, a floating-point number only 0 to 9 | `console_input`, `input_refused` |
| `read_string` (8) | at most `$a1` − 1 characters, a line feed if there is room, then a zero byte. With `$a1` = 1 only the zero byte, with less nothing | `console_input` |
| Input characters beyond U+00FF | the low 8 bits are stored | `input_refused` |
| `read_char` (12) | the first character of the line | `console_input`, `input_refused` |
| `print_int` (1) | signed decimal | `console_output` |
| `print_float` (2), `print_double` (3) | as Java's `Float.toString` and `Double.toString`: the shortest digits that identify the value, at least one after the point, plain for magnitudes from 10⁻³ up to 10⁷ and otherwise as `1.5E10`; also `NaN`, `Infinity` and `-Infinity` | `console_output` |
| `print_char` (11) | the low 8 bits of `$a0` | `console_output` |
| `print_string` (4) | up to the zero byte. If the string runs into inaccessible memory, the characters before that are printed and then exception 4 is raised | `console_output`, `syscall_exceptions` |
| `sbrk` (9) | returns the old end of the heap and rounds the new one up to a multiple of 4. A negative amount, or an end at or beyond `0x10400000`, raises exception 8 | `heap`, `syscall_exceptions` |
| Bad buffer in `read_string` or `read` | the bytes before the bad address are stored, then exception 5 is raised. `read` has written `$v0` by then | `syscall_exceptions` |
| Bad buffer in `write`, bad name in `open` | exception 4, and nothing is written, opened or returned | `syscall_exceptions` |
| Files (13 to 16) | in memory, empty when the program starts. Descriptors 0 to 2 are the console and at most 32 are open; *MARS crashes* when a program asks for more. `open` takes flags 0, 1 and 9 and returns the lowest free descriptor, or −1, which it also returns for a name that is already open. It keeps the descriptor in use even when the file to read does not exist | `files`, `many_files` |
| `read` (14) from descriptor 0 | takes a line and its line feed; what does not fit is left for the next `read`. *MARS* reads piped input without regard to lines | `console_as_a_file` |
| Negative length in 14 or 15 | returns −1. *MARS crashes* | `console_as_a_file` |
