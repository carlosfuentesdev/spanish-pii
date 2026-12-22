"""Hand-written cases, run on both scanners."""

from __future__ import annotations

from types import ModuleType

import pytest

from spanish_pii._pure import KIND_NAMES

CASES: list[tuple[str, list[tuple[str, str, str]]]] = [
    # text, [(kind, matched text, normalised value)]
    ("DNI 12345678Z.", [("DNI", "12345678Z", "12345678Z")]),
    ("dni: 12345678-z", [("DNI", "12345678-z", "12345678Z")]),
    ("12345678Z1", []),
    ("A12345678Z", []),
    ("12345678A", []),  # wrong letter
    ("NIE x-1234567-l", [("NIE", "x-1234567-l", "X1234567L")]),
    ("CIF B12345674 y B1234567D", [("CIF", "B12345674", "B12345674"), ("CIF", "B1234567D", "B1234567D")]),
    (
        "IBAN ES91 2100 0418 4502 0005 1332",
        [("IBAN", "ES91 2100 0418 4502 0005 1332", "ES9121000418450200051332")],
    ),
    ("es9121000418450200051332", [("IBAN", "es9121000418450200051332", "ES9121000418450200051332")]),
    # A wrong IBAN check still leaves a valid account number inside it.
    ("ES92 2100 0418 4502 0005 1332", [("CCC", "2100 0418 4502 0005 1332", "21000418450200051332")]),
    ("cuenta 2100 0418 45 0200051332", [("CCC", "2100 0418 45 0200051332", "21000418450200051332")]),
    ("2100-0418-4502-0005-1332", [("CCC", "2100-0418-4502-0005-1332", "21000418450200051332")]),
    ("4111 1111 1111 1111", [("CARD", "4111 1111 1111 1111", "4111111111111111")]),
    ("4111111111111111", [("CARD", "4111111111111111", "4111111111111111")]),
    ("4111-1111-1111-1112", []),
    ("1111111111111117", []),  # Luhn-valid but no issuer starts with 1
    ("+34 612 345 678", [("PHONE", "+34 612 345 678", "612345678")]),
    ("tel 612345678", [("PHONE", "612345678", "612345678")]),
    ("0034612345678", [("PHONE", "0034612345678", "612345678")]),
    ("912.34.56.78", [("PHONE", "912.34.56.78", "912345678")]),
    ("fijo 91 234 56 78", [("PHONE", "91 234 56 78", "912345678")]),
    ("91-234-56 78", []),  # mixed separators
    ("612 345 6789", []),
    ("9612345678", []),
    ("123456789", []),
    ("34612345678", []),
    ("1234 BCD", [("PLATE", "1234 BCD", "1234BCD")]),
    ("1234-BCA", []),
    ("1234 bcd", []),
    (
        "Escribe a Ana.Lopez@Example.COM.",
        [("EMAIL", "Ana.Lopez@Example.COM", "ana.lopez@example.com")],
    ),
    ("a@b", []),
    ("a@b.c", []),
    ("x@y.z1", []),
    ("a@@b.com", []),
    ("12345678Z@example.com", [("EMAIL", "12345678Z@example.com", "12345678z@example.com")]),
    ("NSS 28/12345678/40", [("NSS", "28/12345678/40", "281234567840")]),
    ("281234567840", [("NSS", "281234567840", "281234567840")]),
    ("Señor Núñez, 12345678Z ñ", [("DNI", "12345678Z", "12345678Z")]),
    ("12345678Z\u00a0y 87654321X", [("DNI", "12345678Z", "12345678Z"), ("DNI", "87654321X", "87654321X")]),
    ("", []),
]


@pytest.mark.parametrize(("text", "expected"), CASES)
def test_cases(engine: ModuleType, text: str, expected: list[tuple[str, str, str]]) -> None:
    got = [(KIND_NAMES[k], text[s:e], value) for s, e, k, value in engine.scan(text)]
    assert got == expected


def test_mask_limits_kinds(engine: ModuleType) -> None:
    text = "12345678Z y 612345678"
    only_phone = 1 << KIND_NAMES.index("PHONE")
    assert [KIND_NAMES[m[2]] for m in engine.scan(text, only_phone)] == ["PHONE"]


def test_scan_many_skips_none_and_empty(engine: ModuleType) -> None:
    items = [None, "nada", "12345678Z", "", "a@example.com"]
    result = engine.scan_many(items)
    assert [i for i, _ in result] == [2, 4]


def test_scan_many_rejects_non_strings(engine: ModuleType) -> None:
    with pytest.raises(TypeError):
        engine.scan_many(["12345678Z", 5])


def test_lone_surrogate(engine: ModuleType) -> None:
    text = "\ud800 12345678Z"
    assert [(s, e) for s, e, _, _ in engine.scan(text)] == [(2, 11)]
