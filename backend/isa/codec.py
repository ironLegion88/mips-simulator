"""Bit fields of instruction words, as the generated instruction tables describe them.

A field is a tuple of pieces (hi, lo, at): word bits hi..lo hold the field's value bits from
`at` upwards. An ordinary field such as bits 15..0 is the single piece (15, 0, 0). A split
field, such as a RISC-V branch offset, has several pieces; ((31, 31, 12), (7, 7, 11),
(30, 25, 5), (11, 8, 1)) says that word bit 31 is value bit 12, word bit 7 is value bit 11,
and so on.
"""


def extract(word, pieces):
    """The unsigned value a field holds in word."""
    value = 0
    for hi, lo, at in pieces:
        value |= ((word >> lo) & ((1 << (hi - lo + 1)) - 1)) << at
    return value


def insert(word, pieces, value):
    """word with the field set to value; value bits outside the field are dropped."""
    for hi, lo, at in pieces:
        ones = (1 << (hi - lo + 1)) - 1
        word = (word & ~(ones << lo)) | (((value >> at) & ones) << lo)
    return word


def mask(pieces):
    """The word bits a field occupies."""
    return insert(0, pieces, -1)


def width(pieces):
    """Bits in the field's value, counting from value bit 0."""
    return max(at + hi - lo + 1 for hi, lo, at in pieces)


def sign_extend(value, bits):
    """value read as a bits-wide two's complement number."""
    value &= (1 << bits) - 1
    return value - (1 << bits) if value >> (bits - 1) else value


def lookup(decode, word):
    """Index of the table entry that word decodes to, or None.

    decode is a generated DECODE table: (mask, {match: index}) pairs, exact words first. The
    generator checks that no two entries can match the same word, apart from exact words,
    which take precedence."""
    for bits, matches in decode:
        index = matches.get(word & bits)
        if index is not None:
            return index
    return None
