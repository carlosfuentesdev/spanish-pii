"""Validators checked against python-stdnum, an independent implementation."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st
from stdnum import luhn
from stdnum.es import ccc, cif, dni, iban, nie

from spanish_pii import validators as v
from spanish_pii._synthetic import Synthetic

digits = st.text(alphabet="0123456789", min_size=1, max_size=30)


@given(st.text(alphabet="0123456789", min_size=8, max_size=8), st.sampled_from("TRWAGMYFPDXBNJZSQVHLCKEIOU"))
def test_dni_matches_stdnum(number: str, letter: str) -> None:
    assert v.is_valid_dni(number + letter) == dni.is_valid(number + letter)


@given(
    st.sampled_from("XYZ"),
    st.text(alphabet="0123456789", min_size=7, max_size=7),
    st.sampled_from("TRWAGMYFPDXBNJZSQVHLCKE"),
)
def test_nie_matches_stdnum(prefix: str, number: str, letter: str) -> None:
    value = prefix + number + letter
    assert v.is_valid_nie(value) == nie.is_valid(value)


@given(
    st.sampled_from("ABCDEFGHJNPQRSUVW"),
    st.text(alphabet="0123456789", min_size=7, max_size=7),
    st.sampled_from("0123456789ABCDEFGHIJ"),
)
def test_cif_matches_stdnum(first: str, number: str, control: str) -> None:
    value = first + number + control
    assert v.is_valid_cif(value) == cif.is_valid(value)


@given(st.text(alphabet="0123456789", min_size=20, max_size=20))
def test_ccc_matches_stdnum(value: str) -> None:
    assert v.is_valid_ccc(value) == ccc.is_valid(value)


@given(st.text(alphabet="0123456789", min_size=22, max_size=22))
def test_iban_matches_stdnum(value: str) -> None:
    assert v.is_valid_iban_es("ES" + value) == iban.is_valid("ES" + value)


@given(st.text(alphabet="0123456789", min_size=13, max_size=19))
def test_card_is_luhn_with_issuer_digit(value: str) -> None:
    expected = luhn.is_valid(value) and value[0] in "23456"
    assert v.is_valid_card(value) == expected


def test_known_examples() -> None:
    assert v.is_valid_dni("12345678Z")
    assert v.is_valid_dni("12345678-z")
    assert not v.is_valid_dni("12345678A")
    assert v.is_valid_nie("X1234567L")
    assert v.is_valid_iban_es("ES91 2100 0418 4502 0005 1332")
    assert not v.is_valid_iban_es("ES92 2100 0418 4502 0005 1332")
    # Worked example published by several NSS validators: 28 12345678 40.
    assert v.is_valid_nss("28 12345678 40")
    assert not v.is_valid_nss("28 12345678 41")


@given(st.text(alphabet="0123456789", min_size=10, max_size=10))
def test_exactly_one_nss_control(prefix: str) -> None:
    valid = [c for c in range(100) if v.is_valid_nss(f"{prefix}{c:02d}")]
    assert len(valid) == 1
    assert valid[0] < 97


@given(st.integers(min_value=0, max_value=2**32))
def test_synthetic_values_are_valid(seed: int) -> None:
    s = Synthetic(seed)
    assert dni.is_valid(s.dni())
    assert nie.is_valid(s.nie())
    assert cif.is_valid(s.cif())
    assert ccc.is_valid(s.ccc())
    assert iban.is_valid(s.iban())
    assert luhn.is_valid(s.card())
    assert v.is_valid_nss(s.nss())


@given(digits)
def test_validators_never_raise(value: str) -> None:
    for check in (
        v.is_valid_dni,
        v.is_valid_nie,
        v.is_valid_cif,
        v.is_valid_nss,
        v.is_valid_ccc,
        v.is_valid_iban_es,
        v.is_valid_card,
    ):
        check(value)
