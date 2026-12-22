"""The examples in the docstrings and in the README are real output."""

from __future__ import annotations

import doctest

import spanish_pii
from spanish_pii import Pseudonymizer, detect, find


def test_docstrings(backend: str) -> None:
    for module in (spanish_pii, detect):
        result = doctest.testmod(module)
        assert result.failed == 0


def test_readme_examples(backend: str) -> None:
    pz = Pseudonymizer(b"example key - do not use it")
    assert pz.text("12345678Z") == pz.text("12345678-z") == "<DNI_lgeedckkffpdbndh>"
    assert pz.text("ana@example.com") == "<EMAIL_eggpabngbnilkblk>"
    assert pz.text("tel +34 612 345 678") == "tel <PHONE_ahjgakpcalbpkfeh>"
    got = [
        (m.kind.value, m.start, m.end, m.value) for m in find("Mi DNI es 12345678-z y mi móvil 612 345 678")
    ]
    assert got == [("DNI", 10, 20, "12345678Z"), ("PHONE", 32, 43, "612345678")]
