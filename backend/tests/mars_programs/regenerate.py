"""Recapture from MARS what the test programs should print.

usage: python backend/tests/mars_programs/regenerate.py path/to/Mars4_5.jar [name-filter]

Runs each program of this folder and of conformance/mips32/programs through MARS on the command
line, feeding NAME.in when there is one, and writes what it prints to NAME.out. MARS is started as

    java -jar Mars4_5.jar nc sm 1000000 NAME.asm < NAME.in

that is: no copyright banner (nc), starting at a global main (sm), and stopping after a
million instructions. Line endings become \\n and the line break MARS adds after the
program's own output is dropped.

A program that MARS stops with an error, or that hits the instruction limit, is reported and its
.out file is left alone. Only the conformance programs called error_* are meant to end that
way; for them MARS's message goes to NAME.error. A program with a "#! mars:" line, which says
how MARS differs, is left out. One with "#! text_base: 0x80000000" is given to MARS as an ordinary
program whose handler is in .ktext.
"""
import concurrent.futures
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
CONFORMANCE = HERE.parents[2] / "conformance" / "mips32" / "programs"
FAILURE = re.compile(r"Error in (?:.*? line \d+)?: (.*)")
OTHER_FAILURES = ("Processing terminated", "maximum step limit", "Error occurred during initialization of VM")


def capture(jar, program):
    """What MARS prints for the program, and its error message or None."""
    source = program.read_text(encoding="utf-8")
    given = program.with_suffix(".in")
    with tempfile.TemporaryDirectory() as folder:       # where the file services write, too
        if "#! text_base: 0x80000000" in source:
            source = source.replace("\nhandler:", "\n        .ktext 0x80000180\nhandler:", 1)
        copy = pathlib.Path(folder) / program.name
        copy.write_text(source, encoding="utf-8")
        done = subprocess.run(["java", "-jar", str(jar.resolve()), "nc", "sm", "1000000", copy.name], cwd=folder,
                              input=given.read_bytes() if given.exists() else b"", capture_output=True, timeout=120)
    # MARS writes to the standard output only; the rest is Java failing. The exit code says nothing, as
    # exit2 sets it
    if done.stderr:
        raise RuntimeError(done.stderr.decode("utf-8", errors="replace").strip())
    text = done.stdout.decode("utf-8").replace("\r\n", "\n")
    failure = FAILURE.search(text)
    if failure:
        return text[:failure.start()], failure[1].strip()
    if any(mark in text for mark in OTHER_FAILURES):
        raise RuntimeError(text.strip())
    if not text.endswith("\n"):
        raise RuntimeError("MARS did not end its output with a line break")
    return text[:-1], None


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    jar = pathlib.Path(sys.argv[1])
    if not jar.is_file():
        sys.exit(f"{jar} is not a file")
    only = sys.argv[2] if len(sys.argv) > 2 else ""
    failed = 0
    programs = [p for p in sorted(HERE.glob("*.asm")) + sorted(CONFORMANCE.glob("*.asm"))
                if only in p.stem and not re.search("^#! mars:", p.read_text(encoding="utf-8"), re.M)]
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        captures = [pool.submit(capture, jar, program) for program in programs]
    for program, captured in zip(programs, captures):
        try:
            output, error = captured.result()
            if (error is not None) != program.stem.startswith("error_"):
                raise RuntimeError(error or "MARS did not stop with an error")
        except (RuntimeError, subprocess.TimeoutExpired) as problem:
            failed += 1
            print(f"FAIL {program.stem}: {problem}")
            continue
        program.with_suffix(".out").write_bytes(output.encode("utf-8"))
        if error is not None:
            program.with_suffix(".error").write_bytes((error + "\n").encode("utf-8"))
        print(f"ok   {program.stem}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
