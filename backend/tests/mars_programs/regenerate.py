"""Recapture the expected output of the programs in this folder from MARS.

usage: python backend/tests/mars_programs/regenerate.py path/to/Mars4_5.jar [name-filter]

Runs each NN_name.asm through MARS on the command line, feeding NN_name.in when there is
one, and writes what it prints to NN_name.out. MARS is started as

    java -jar Mars4_5.jar nc sm 1000000 NN_name.asm < NN_name.in

that is: no copyright banner (nc), starting at a global main (sm), and stopping after a
million instructions. Line endings become \\n and the line break MARS adds after the
program's own output is dropped. A program that MARS stops with an error, or that hits
the instruction limit, is reported and its .out file is left alone.
"""
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).parent
FAILURE_MARKS = ("Error in ", "Processing terminated", "maximum step limit")


def capture(jar, program):
    given = program.with_suffix(".in")
    with open(given if given.exists() else "nul" if sys.platform == "win32" else "/dev/null", "rb") as stdin:
        done = subprocess.run(["java", "-jar", str(jar), "nc", "sm", "1000000", str(program)],
                              stdin=stdin, capture_output=True, timeout=120)
    text = (done.stdout + done.stderr).decode("utf-8").replace("\r\n", "\n")
    if done.returncode != 0 or any(mark in text for mark in FAILURE_MARKS):
        raise RuntimeError(text.strip() or f"java exited with {done.returncode}")
    if not text.endswith("\n"):
        raise RuntimeError("MARS did not end its output with a line break")
    return text[:-1]


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    jar = pathlib.Path(sys.argv[1])
    only = sys.argv[2] if len(sys.argv) > 2 else ""
    failed = 0
    for program in sorted(HERE.glob("*.asm")):
        if only not in program.stem:
            continue
        try:
            output = capture(jar, program)
        except (RuntimeError, subprocess.TimeoutExpired) as error:
            failed += 1
            print(f"FAIL {program.stem}: {error}")
            continue
        program.with_suffix(".out").write_bytes(output.encode("utf-8"))
        print(f"ok   {program.stem}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
