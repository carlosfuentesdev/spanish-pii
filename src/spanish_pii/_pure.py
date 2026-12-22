"""Pure-Python reference scanner.

It produces exactly the same results as the C++ scanner in ``src/cpp`` and is
used when the compiled module is not available, as the oracle in the
differential tests, and as the baseline in the benchmark. The rules are
described in ``docs/detection-rules.md``.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable

from . import validators as v

# Kind values, in priority order. Must match spii::Kind in scanner.hpp.
KIND_NAMES = ("IBAN", "CCC", "CARD", "NSS", "NIE", "CIF", "DNI", "PHONE", "PLATE", "EMAIL")
ALL_KINDS = (1 << len(KIND_NAMES)) - 1
IBAN, CCC, CARD, NSS, NIE, CIF, DNI, PHONE, PLATE, EMAIL = range(len(KIND_NAMES))

RawMatch = tuple[int, int, int, str]

_B = r"(?<![A-Za-z0-9])"
_E = r"(?![A-Za-z0-9])"

_PATTERNS: dict[int, re.Pattern[str]] = {
    IBAN: re.compile(_B + r"[Ee][Ss][0-9]{2}(?: ?[0-9]{4}){5}" + _E),
    CCC: re.compile(
        _B
        + r"(?:[0-9]{4}([ -])[0-9]{4}\1[0-9]{4}\1[0-9]{4}\1[0-9]{4}"
        + r"|[0-9]{4}[ -]?[0-9]{4}[ -]?[0-9]{2}[ -]?[0-9]{10})"
        + _E
    ),
    CARD: re.compile(
        _B
        + r"(?:[0-9]{4}([ -])[0-9]{4}\1[0-9]{4}\1[0-9]{4}"
        + r"|[0-9]{4}([ -])[0-9]{6}\2[0-9]{5}"
        + r"|[0-9]{13,19})"
        + _E
    ),
    NSS: re.compile(_B + r"[0-9]{2}[ /-]?[0-9]{8}[ /-]?[0-9]{2}" + _E),
    NIE: re.compile(_B + r"[XYZxyz][- ]?[0-9]{7}[- ]?[A-Za-z]" + _E),
    CIF: re.compile(_B + r"[ABCDEFGHJNPQRSUVWabcdefghjnpqrsuvw][- ]?[0-9]{7}[0-9A-Ja-j]" + _E),
    DNI: re.compile(_B + r"[0-9]{8}[- ]?[A-Za-z]" + _E),
    PHONE: re.compile(
        _B
        + r"(?:(?:\+|00)34[ -]?)?"
        + r"(?:[6789][0-9]{2}([ .-])[0-9]{3}\1[0-9]{3}"
        + r"|[6789][0-9]{2}([ .-])[0-9]{2}\2[0-9]{2}\2[0-9]{2}"
        + r"|[6789][0-9]([ .-])[0-9]{3}\3[0-9]{2}\3[0-9]{2}"
        + r"|[6789][0-9]{8})"
        + _E
    ),
    PLATE: re.compile(_B + r"[0-9]{4}[ -]?[BCDFGHJKLMNPRSTVWXYZ]{3}" + _E),
}

_EMAIL_RUN = re.compile(r"[A-Za-z0-9._%+@-]+")
_EMAIL_FULL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
_HAS_DIGIT = re.compile(r"[0-9]")

_VALIDATORS: dict[int, Callable[[str], bool]] = {
    IBAN: v._iban_es,
    CCC: v._ccc,
    CARD: v._card,
    NSS: v._nss,
    NIE: v._nie,
    CIF: v._cif,
    DNI: v._dni,
}


def _canonical(kind: int, raw: str) -> str:
    if kind == EMAIL:
        return raw.translate(_LOWER)
    c = v.canonical(raw)
    if kind == PHONE:
        c = c[-9:]
    return c


_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


def scan(text: str, mask: int = ALL_KINDS) -> list[RawMatch]:
    """Return ``(start, end, kind, canonical)`` for every match in ``text``."""
    found: list[RawMatch] = []
    if _HAS_DIGIT.search(text):
        for kind, pattern in _PATTERNS.items():
            if not mask & (1 << kind):
                continue
            check = _VALIDATORS.get(kind)
            for m in pattern.finditer(text):
                canon = _canonical(kind, m.group())
                if check is None or check(canon):
                    found.append((m.start(), m.end(), kind, canon))
    if "@" in text and mask & (1 << EMAIL):
        for m in _EMAIL_RUN.finditer(text):
            run = m.group().rstrip(".")
            if run and _EMAIL_FULL.fullmatch(run):
                start = m.start()
                found.append((start, start + len(run), EMAIL, _canonical(EMAIL, run)))
    if len(found) < 2:
        return found
    found.sort(key=lambda s: (s[0], s[0] - s[1], s[2]))
    out: list[RawMatch] = []
    last_end = 0
    for s in found:
        if not out or s[0] >= last_end:
            out.append(s)
            last_end = s[1]
    return out


def scan_many(items: Iterable[str | None], mask: int = ALL_KINDS) -> list[tuple[int, list[RawMatch]]]:
    """Scan each item; return ``(index, matches)`` for items with matches."""
    result: list[tuple[int, list[RawMatch]]] = []
    for i, item in enumerate(items):
        if item is None:
            continue
        if not isinstance(item, str):
            raise TypeError("expected str")
        matches = scan(item, mask)
        if matches:
            result.append((i, matches))
    return result
