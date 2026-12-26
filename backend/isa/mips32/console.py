"""Numbers as text on the console: what the read syscalls accept and what the print syscalls write, as in MARS."""
import math
import re
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_EVEN

from backend.isa.mips32.fpu import bits_to_double, bits_to_float32, float_to_bits32

# What each read syscall accepts, for the message shown when input is rejected
INPUT_EXPECTED = {5: "an integer", 6: "a number", 7: "a number", 12: "a character"}

# The numbers MARS accepts, which are the ones Java's Integer.parseInt and Double.parseDouble do.
# Python's int() and float() also take digit separators (1_000) and lower-case nan and inf.
# parseInt takes the digits of any script (up to U+FFFF), parseDouble only 0 to 9.
_INT_INPUT = re.compile(r"[+-]?\d+")
_FLOAT_INPUT = re.compile(r"([+-]?(?:NaN|Infinity|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?))|"
                          r"([+-]?0[xX](?:[0-9a-fA-F]+\.?[0-9a-fA-F]*|\.[0-9a-fA-F]+)[pP][+-]?\d+)", re.ASCII)
# What Java's trim() drops around a number. Python's strip() would also drop other spaces, such as U+00A0.
TRIMMED = "".join(map(chr, range(0x21)))


def parse_int_input(text):
    if not _INT_INPUT.fullmatch(text) or max(text) > "\uffff":
        raise ValueError(f"not an integer: {text!r}")
    return int(text)


def parse_float_input(text):
    match = _FLOAT_INPUT.fullmatch(text)
    if match is None and text[-1:] in ("f", "F", "d", "D"):     # a Java suffix, as in 1.5f
        match = _FLOAT_INPUT.fullmatch(text[:-1])
        if match and match.group().endswith(("NaN", "Infinity")):
            match = None
    if match is None:
        raise ValueError(f"not a number: {text!r}")
    try:
        return float(match[1]) if match[1] else float.fromhex(match[2])
    except OverflowError:       # only fromhex raises it; a decimal that is too big reads as infinity
        return -math.inf if match[2].startswith("-") else math.inf


def _format_special(value):
    if math.isnan(value):
        return "NaN"
    if math.isinf(value):
        return "Infinity" if value > 0 else "-Infinity"
    return None


def _java_text(value, shortest, round_trips):
    """value laid out as Java's Float.toString/Double.toString, which MARS prints with.
    shortest: the shortest decimal text that round-trips; round_trips(text) checks a candidate.
    Java writes at least two significant digits, using plain notation for magnitudes from
    1e-3 up to 1e7 and d.dddE<n> otherwise, always with a digit after the point."""
    if value == 0:
        return "-0.0" if math.copysign(1.0, value) < 0 else "0.0"
    d = Decimal(shortest)
    if len(d.normalize().as_tuple().digits) == 1:
        # Of the two-digit decimals, Java picks the one closest to the exact value; it differs
        # from d.0 only for the least precise subnormals (Float.MIN_VALUE prints as 1.4E-45)
        exact = Decimal(value)
        two = exact.quantize(Decimal(1).scaleb(exact.adjusted() - 1), rounding=ROUND_HALF_EVEN)
        if round_trips(str(two)):
            d = two
    sign, digits, _ = d.normalize().as_tuple()
    digits = "".join(map(str, digits))
    point = d.normalize().adjusted()                   # power of ten of the first digit
    if 1e-3 <= abs(value) < 1e7:
        if point >= 0:
            whole = digits[:point + 1].ljust(point + 1, "0")
            text = f"{whole}.{digits[point + 1:] or '0'}"
        else:
            text = "0." + "0" * (-point - 1) + digits
    else:
        text = f"{digits[0]}.{digits[1:] or '0'}E{point}"
    return ("-" if sign else "") + text


def format_float32(bits):
    """A single-precision value as MARS prints it."""
    value = bits_to_float32(bits)
    special = _format_special(value)
    if special:
        return special

    def round_trips(text):
        return bits_to_float32(float_to_bits32(float(text))) == value

    # The nearest decimal of each length is tried first, then its neighbours on both sides: next to a
    # power of two the nearest one can fail where the one on the other side round-trips
    exact = Decimal(value)
    candidates = (str(exact.quantize(Decimal(1).scaleb(exact.adjusted() - precision + 1), rounding=rounding))
                  for precision in range(1, 10)     # nine digits always do
                  for rounding in (ROUND_HALF_EVEN, ROUND_FLOOR, ROUND_CEILING))
    return _java_text(value, next(filter(round_trips, candidates)), round_trips)


def format_double(bits64):
    """A double-precision value as MARS prints it."""
    value = bits_to_double(bits64)
    return _format_special(value) or _java_text(value, repr(value), lambda t: float(t) == value)
