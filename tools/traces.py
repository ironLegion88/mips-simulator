#!/usr/bin/env python3
"""Records, checks and compares execution traces (docs/spec/trace-v1.md).

    python tools/traces.py run FILE [--input FILE] [--limit N] [--out FILE]   the trace of a program
    python tools/traces.py diff EXPECTED ACTUAL [--strict]                    where two traces part
    python tools/traces.py check [NAME ...]                                   compare with the reference traces
    python tools/traces.py update [NAME ...]                                  rewrite the reference traces

The reference traces are in conformance/mips32/traces/, one per program: NAME.jsonl, and
NAME.timing.json with the statistics of the timing model's default configuration. A program's input
lines are in NAME.in beside it. backend/tests/test_golden_traces.py makes the same check, so CI fails
when the simulator does anything a reference trace does not say. After an intended change, run update
and read the diff of the traces before committing it.
"""
import argparse
import json
import logging
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend import trace, tracer  # noqa: E402

PROGRAM_DIRS = (ROOT / "backend" / "tests" / "mars_programs", ROOT / "conformance" / "mips32" / "programs")
TRACES = ROOT / "conformance" / "mips32" / "traces"


def programs():
    """Every program with a reference trace, by name."""
    found = {}
    for path in sorted(p for directory in PROGRAM_DIRS for p in directory.glob("*.asm")):
        if path.stem in found:
            raise ValueError(f"two programs are called {path.stem}: {found[path.stem]} and {path}")
        found[path.stem] = path
    return found


def text(path):
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def record(path, inputs=None, limit=tracer.STEP_LIMIT):
    """Runs a program and returns the lines of its trace and its timing summary."""
    given = path.with_suffix(".in")
    if inputs is None:
        inputs = text(given).splitlines() if given.exists() else []
    source = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path.name
    sim = tracer.load(text(path))
    lines = list(tracer.run(sim, inputs, source, limit))
    view = sim.timing.view()
    timing = {"stats": view["stats"], "l1i": view["cache"]["l1i"]["stats"], "l1d": view["cache"]["l1d"]["stats"]}
    return lines, timing


def reference_files(name, traces=TRACES):
    return traces / f"{name}.jsonl", traces / f"{name}.timing.json"


def problems(name, lines, timing, traces=TRACES):
    """What differs between a program's run and its reference trace, as text, or None."""
    trace_file, timing_file = reference_files(name, traces)
    missing = [f.name for f in (trace_file, timing_file) if not f.exists()]
    if missing:
        return f"no {' or '.join(missing)}; run tools/traces.py update {name}"
    try:
        found = trace.diff(text(trace_file).splitlines(), lines, strict=True)
    except ValueError as e:         # a TraceError, or bytes that are not UTF-8
        return f"{trace_file.name} is not a valid trace: {e}"
    if found is not None:
        return str(found)
    actual = json.loads(json.dumps(timing))
    try:
        expected = {part: dict(values) for part, values in dict(json.loads(text(timing_file))).items()}
    except (ValueError, TypeError):
        return f"{timing_file.name} is not valid"
    if expected != actual:
        parts = [f"  {part}.{key}: expected {json.dumps(expected.get(part, {}).get(key))}, actual {json.dumps(value)}"
                 for part in actual for key, value in actual[part].items() if expected.get(part, {}).get(key) != value]
        return "\n".join(["the instructions match but the timing differs"] + parts)
    return None


def strays(traces=TRACES):
    """Trace and timing files that belong to no program."""
    known = {path.name for name in programs() for path in reference_files(name, traces)}
    return sorted(path for pattern in ("*.jsonl", "*.timing.json") for path in traces.glob(pattern)
                  if path.name not in known)


def write(name, lines, timing, traces=TRACES):
    trace_file, timing_file = reference_files(name, traces)
    traces.mkdir(parents=True, exist_ok=True)
    trace_file.write_bytes(("\n".join(trace.compact(lines)) + "\n").encode("ascii"))
    timing_file.write_bytes((json.dumps(timing, indent=1) + "\n").encode("ascii"))


def _selected(names):
    known = programs()
    unknown = [name for name in names if name not in known]
    if unknown:
        sys.exit(f"no program called {', '.join(unknown)}")
    return {name: known[name] for name in names} if names else known


def _positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError(f"expected a number from 1, got {value}")
    return number


def cmd_run(args):
    inputs = text(pathlib.Path(args.input)).splitlines() if args.input else None
    lines, _ = record(pathlib.Path(args.file).resolve(), inputs, args.limit)
    data = "\n".join(lines) + "\n"
    if args.out:
        pathlib.Path(args.out).write_bytes(data.encode("ascii"))
    else:
        sys.stdout.write(data)
    return 0


def cmd_diff(args):
    with open(args.expected, encoding="utf-8") as expected, open(args.actual, encoding="utf-8") as actual:
        found = trace.diff(expected, actual, args.strict)
    print("the traces match" if found is None else found)
    return 0 if found is None else 1


def cmd_check(args):
    failed = 0
    for name, path in _selected(args.names).items():
        try:
            problem = problems(name, *record(path))
        except ValueError as e:
            problem = f"does not run: {e}"
        if problem:
            failed += 1
            print(f"{name}: {problem}")
    if not args.names:
        for path in strays():
            failed += 1
            print(f"{path.name}: no program has this name")
    print("the reference traces match" if not failed else f"{failed} problem(s)")
    return 1 if failed else 0


def cmd_update(args):
    failed = 0
    for name, path in _selected(args.names).items():
        try:
            lines, timing = record(path)
        except ValueError as e:
            failed += 1
            print(f"{name}: does not run, so its trace stays as it was: {e}")
            continue
        if problems(name, lines, timing):
            write(name, lines, timing)
            print(f"wrote {name}")
    if not args.names:
        for path in strays():
            path.unlink()
            print(f"removed {path.name}")
    return 1 if failed else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="write the trace of a program")
    run.add_argument("file")
    run.add_argument("--input", help="a file of input lines (default: FILE with the suffix .in, if there is one)")
    run.add_argument("--limit", type=_positive, default=tracer.STEP_LIMIT, help="stop after this many instructions")
    run.add_argument("--out", help="write here instead of to the terminal")
    run.set_defaults(do=cmd_run)
    diff = commands.add_parser("diff", help="show the first difference between two traces")
    diff.add_argument("expected", help="may be shortened to checksums")
    diff.add_argument("actual", help="must be complete")
    diff.add_argument("--strict", action="store_true", help="compare names, echo, source and message too")
    diff.set_defaults(do=cmd_diff)
    for name, do, about in (("check", cmd_check, "compare programs with their reference traces"),
                            ("update", cmd_update, "rewrite the reference traces that differ")):
        command = commands.add_parser(name, help=about)
        command.add_argument("names", nargs="*", metavar="NAME", help="default: every program")
        command.set_defaults(do=do)
    args = parser.parse_args(argv)
    try:
        return args.do(args)
    except (trace.TraceError, ValueError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)       # the simulator logs each error a program is meant to end in
    sys.exit(main())
