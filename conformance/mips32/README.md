# MIPS32 conformance programs and traces

What a MIPS32 engine has to do to behave like Opcodile, instruction by instruction. The format, the rules for comparing two traces and the choices this machine makes where MIPS32 leaves one are in [`docs/spec/trace-v1.md`](../../docs/spec/trace-v1.md).

- `programs/`: short programs, each for a group of those choices. Together with the 23 longer ones in [`backend/tests/mars_programs/`](../../backend/tests/mars_programs/) they execute every instruction, take and pass over every branch, raise every exception with and without a handler, and call every syscall.
- `traces/`: for each program `NAME.jsonl`, its trace, and `NAME.timing.json`, the statistics of the pipeline and cache model with its default configuration.

## Checking another engine

A trace's first line holds the program as words and bytes, the starting registers and the console input, so an engine needs no assembler:

1. Read the header of `traces/NAME.jsonl` and run that image.
2. Write a complete trace in the same format.
3. Run `python tools/traces.py diff conformance/mips32/traces/NAME.jsonl yours.jsonl`. It prints the first instruction that differs, or `the traces match`.

The programs named `error_*` are meant to end in an error.

## Files beside a program

| File | Holds |
|---|---|
| `NAME.in` | the console input, one line per read |
| `NAME.out` | what MARS 4.5 prints for the program |
| `NAME.error` | the message MARS stops with, if it does |

A program without a `.out` file has a `#! mars:` line that says how MARS differs. `python backend/tests/mars_programs/regenerate.py path/to/Mars4_5.jar` captures these files again.

Two comments do what the assembler has no notation for: `#! text_base: 0x80000000` loads the program in the kernel text segment, where word 96 is the exception handler, and `nop #= 0x00294842` puts that word in place of the `nop`.

## Changing something

After an intended change to the simulator, or a new program, run `python tools/traces.py update` and read the diff of the traces before committing it.
