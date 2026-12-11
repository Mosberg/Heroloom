# Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
"""Small helpers that reproduce JavaScript behaviour, so the Python port gives the same text as the JS app."""
from __future__ import annotations

import math
import re
from functools import lru_cache

_NAMED_GROUP = re.compile(r"\(\?<(?![=!])")


@lru_cache(maxsize=4096)
def js_re(src: str, flags: str = "") -> re.Pattern:
    """Compile a JavaScript regex source. \\w, \\d and \\b are ASCII in JS (without the u flag), as with re.ASCII."""
    f = re.A
    if "i" in flags:
        f |= re.I
    if "m" in flags:
        f |= re.M
    if "s" in flags:
        f |= re.S
    return re.compile(_NAMED_GROUP.sub("(?P<", src), f)


def js_str(v) -> str:
    """String(v) as JavaScript writes it: true/false, 1 not 1.0, null → "null"."""
    if v is True:
        return "true"
    if v is False:
        return "false"
    if v is None:
        return "null"
    if isinstance(v, float):
        if math.isnan(v):
            return "NaN"
        if math.isinf(v):
            return "Infinity" if v > 0 else "-Infinity"
        if v == int(v) and abs(v) < 1e21:
            return str(int(v))
        return repr(v)
    return str(v)


def js_round(x: float) -> int:
    """Math.round: halves round up (towards +∞), unlike Python's banker's rounding."""
    return math.floor(x + 0.5)


def to_fixed(x: float, n: int) -> str:
    """Number.prototype.toFixed: the exact binary value rounded half away from zero."""
    from decimal import Decimal, ROUND_HALF_UP
    return str(Decimal(x).quantize(Decimal(1).scaleb(-n), rounding=ROUND_HALF_UP)) if n else str(int(Decimal(x).quantize(Decimal(1), rounding=ROUND_HALF_UP)))


_NUM_TOKEN = re.compile(r"\d+|.", re.S)
# ICU root collation (CLDR / DUCET) order of ASCII whitespace, punctuation and symbols; all of them sort before digits,
# and digits before letters
_PUNCT = "\t\n\r " + "_-,;:!?.'\"()[]{}@*/\\&#%`^+<=>|~$"


def _ch_key(t: str):
    if t.isdigit():
        return (1, int(t), "")
    if t.isalpha():
        return (2, 0, t.casefold())
    i = _PUNCT.find(t)
    return (0, i if i >= 0 else 100 + ord(t), "")


def icu_key(s: str, numeric: bool = False):
    """Sort key approximating String.prototype.localeCompare (ICU root collation), optionally with {numeric: true}:
    case-insensitive first, ties broken by the raw string (upper-case first, as Node orders them)."""
    toks = _NUM_TOKEN.findall(s) if numeric else list(s)
    return [_ch_key(t) for t in toks], s


def natural_key(s: str):
    """localeCompare(…, undefined, {numeric: true})"""
    return icu_key(s, numeric=True)


def is_truthy(v) -> bool:
    """JavaScript truthiness for JSON values: "", 0, null, false are falsy; [] and {} are truthy."""
    if v is None or v is False:
        return False
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v != 0 and not (isinstance(v, float) and math.isnan(v))
    if isinstance(v, str):
        return v != ""
    return True
