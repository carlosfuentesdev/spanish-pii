"""Check-digit validators for Spanish identifiers.

Every function accepts the usual separators (spaces, hyphens, dots and
slashes) and either case, and returns ``True`` only when the check digits are
right. A valid check digit says nothing about whether the identifier was ever
issued to anyone.

Sources of the algorithms are listed in ``docs/detection-rules.md``.
"""

from __future__ import annotations

__all__ = [
    "canonical",
    "is_valid_card",
    "is_valid_ccc",
    "is_valid_cif",
    "is_valid_dni",
    "is_valid_iban_es",
    "is_valid_nie",
    "is_valid_nss",
]

_DNI_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"
_CIF_FIRST = "ABCDEFGHJNPQRSUVW"
_CIF_LETTERS = "JABCDEFGHI"
_CCC_WEIGHTS = (1, 2, 4, 8, 5, 10, 9, 7, 3, 6)


def canonical(value: str) -> str:
    """Remove everything but ASCII letters and digits and upper-case it."""
    return "".join(c for c in value if c.isascii() and c.isalnum()).upper()


def _digits(value: str) -> bool:
    return value.isascii() and value.isdigit()


def _dni(c: str) -> bool:
    return len(c) == 9 and _digits(c[:8]) and c[8] == _DNI_LETTERS[int(c[:8]) % 23]


def _nie(c: str) -> bool:
    if len(c) != 9 or c[0] not in "XYZ" or not _digits(c[1:8]):
        return False
    return c[8] == _DNI_LETTERS[int(str("XYZ".index(c[0])) + c[1:8]) % 23]


def _cif(c: str) -> bool:
    if len(c) != 9 or c[0] not in _CIF_FIRST or not _digits(c[1:8]):
        return False
    total = 0
    for i, ch in enumerate(c[1:8]):
        d = int(ch)
        if i % 2 == 0:
            d *= 2
            total += d // 10 + d % 10
        else:
            total += d
    check = (10 - total % 10) % 10
    return c[8] == str(check) or c[8] == _CIF_LETTERS[check]


def _nss(c: str) -> bool:
    if len(c) != 12 or not _digits(c):
        return False
    province, number, control = int(c[:2]), int(c[2:10]), int(c[10:])
    base = province * 10_000_000 + number if number < 10_000_000 else int(c[:10])
    return base % 97 == control


def _ccc_digit(ten: str) -> int:
    r = sum(int(d) * w for d, w in zip(ten, _CCC_WEIGHTS, strict=True)) % 11
    return r if r < 2 else 11 - r


def _ccc(c: str) -> bool:
    if len(c) != 20 or not _digits(c):
        return False
    return int(c[8]) == _ccc_digit("00" + c[:8]) and int(c[9]) == _ccc_digit(c[10:])


def _iban_es(c: str) -> bool:
    if len(c) != 24 or not c.startswith("ES") or not _digits(c[2:]):
        return False
    return int(c[4:] + "1428" + c[2:4]) % 97 == 1 and _ccc(c[4:])


def _card(c: str) -> bool:
    if not 13 <= len(c) <= 19 or not _digits(c) or c[0] not in "23456":
        return False
    total = 0
    for i, ch in enumerate(reversed(c)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def is_valid_dni(value: str) -> bool:
    """DNI: eight digits and a letter, ``number % 23`` picks the letter."""
    return _dni(canonical(value))


def is_valid_nie(value: str) -> bool:
    """NIE: X, Y or Z (read as 0, 1, 2), seven digits and a DNI letter."""
    return _nie(canonical(value))


def is_valid_cif(value: str) -> bool:
    """NIF of a legal entity (formerly CIF): letter, seven digits, control.

    The control may be a digit or a letter; like python-stdnum, either form
    is accepted for every entity type.
    """
    return _cif(canonical(value))


def is_valid_nss(value: str) -> bool:
    """Social Security affiliation number: 2 + 8 digits and a mod-97 control."""
    return _nss(canonical(value))


def is_valid_ccc(value: str) -> bool:
    """Old 20-digit Spanish bank account number (CCC)."""
    return _ccc(canonical(value))


def is_valid_iban_es(value: str) -> bool:
    """Spanish IBAN: ISO 13616 mod-97 check plus the inner CCC check digits."""
    return _iban_es(canonical(value))


def is_valid_card(value: str) -> bool:
    """Payment card: 13 to 19 digits starting with 2 to 6, Luhn check."""
    return _card(canonical(value))
