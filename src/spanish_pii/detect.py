"""Finding Spanish personal identifiers in text."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from . import _backend, _pure

__all__ = ["Kind", "Match", "find", "kinds_mask"]


class Kind(StrEnum):
    """Kinds of identifier, in the order used to break ties."""

    IBAN = "IBAN"  #: Spanish IBAN (ES + 22 digits)
    CCC = "CCC"  #: old 20-digit bank account number
    CARD = "CARD"  #: payment card number (Luhn)
    NSS = "NSS"  #: Social Security affiliation number
    NIE = "NIE"  #: foreigner identity number
    CIF = "CIF"  #: tax number of a legal entity
    DNI = "DNI"  #: national identity number
    PHONE = "PHONE"  #: Spanish phone number (format only)
    PLATE = "PLATE"  #: current-format car plate (format only)
    EMAIL = "EMAIL"  #: e-mail address (format only)


_KINDS = tuple(Kind(name) for name in _pure.KIND_NAMES)
_INDEX = {k: i for i, k in enumerate(_KINDS)}


@dataclass(frozen=True, slots=True)
class Match:
    """One identifier found in a string.

    ``start`` and ``end`` index the original string, ``text`` is the matched
    text as written and ``value`` its normalised form (no separators, upper
    case; e-mail addresses in lower case; phones without the +34 prefix).
    """

    kind: Kind
    start: int
    end: int
    text: str
    value: str


def kinds_mask(kinds: Iterable[Kind | str] | None) -> int:
    """Bit mask for the given kinds; ``None`` means every kind."""
    if kinds is None:
        return _pure.ALL_KINDS
    mask = 0
    for k in kinds:
        try:
            mask |= 1 << _INDEX[Kind(str(k).upper())]
        except ValueError:
            raise ValueError(f"unknown kind {k!r}; expected one of {', '.join(_KINDS)}") from None
    return mask


def kind_from_index(index: int) -> Kind:
    return _KINDS[index]


def find(text: str, kinds: Iterable[Kind | str] | None = None) -> list[Match]:
    """Return the identifiers in ``text``, sorted and non-overlapping.

    >>> [m.kind for m in find("DNI 12345678Z, tel. +34 612 345 678")]
    [<Kind.DNI: 'DNI'>, <Kind.PHONE: 'PHONE'>]
    """
    return [
        Match(_KINDS[k], s, e, text[s:e], value) for s, e, k, value in _backend.scan(text, kinds_mask(kinds))
    ]
