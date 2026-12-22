"""Random identifiers with valid check digits, for tests and benchmarks.

Every value is generated from a seeded random number generator; none is
taken from a real person or company. A random number with a correct check
digit may still coincide with an identifier that exists, so generated data
must only be used for testing. E-mail addresses use the domains reserved for
documentation (RFC 2606).
"""

from __future__ import annotations

import random

from . import validators as v

_CONSONANTS = "BCDFGHJKLMNPRSTVWXYZ"
_EMAIL_DOMAINS = ("example.com", "example.org", "example.net")


class Synthetic:
    def __init__(self, seed: int = 0) -> None:
        self.r = random.Random(seed)

    def digits(self, n: int) -> str:
        return "".join(self.r.choice("0123456789") for _ in range(n))

    def dni(self) -> str:
        n = self.digits(8)
        return n + v._DNI_LETTERS[int(n) % 23]

    def nie(self) -> str:
        p = self.r.choice("XYZ")
        n = self.digits(7)
        return p + n + v._DNI_LETTERS[int(str("XYZ".index(p)) + n) % 23]

    def cif(self) -> str:
        first = self.r.choice(v._CIF_FIRST)
        body = self.digits(7)
        valid = [c for c in "0123456789JABCDEFGHI" if v._cif(first + body + c)]
        return first + body + self.r.choice(valid)

    def nss(self) -> str:
        province = f"{self.r.randint(1, 52):02d}"
        number = self.digits(8)
        n = int(number)
        base = int(province) * 10_000_000 + n if n < 10_000_000 else int(province + number)
        return f"{province}{number}{base % 97:02d}"

    def ccc(self) -> str:
        bank, branch, account = self.digits(4), self.digits(4), self.digits(10)
        dc = f"{v._ccc_digit('00' + bank + branch)}{v._ccc_digit(account)}"
        return bank + branch + dc + account

    def iban(self) -> str:
        ccc = self.ccc()
        check = 98 - int(ccc + "142800") % 97
        return f"ES{check:02d}{ccc}"

    def card(self) -> str:
        length = self.r.choice((15, 16, 16, 16))
        prefix = "37" if length == 15 else self.r.choice(("4", "51", "52", "53", "54", "55"))
        body = prefix + self.digits(length - len(prefix) - 1)
        for d in "0123456789":
            if v._card(body + d):
                return body + d
        raise AssertionError("unreachable")

    def phone(self) -> str:
        return self.r.choice("6789") + self.digits(8)

    def plate(self) -> str:
        return self.digits(4) + "".join(self.r.choice(_CONSONANTS) for _ in range(3))

    def email(self) -> str:
        return f"user{self.r.randint(1, 10**7)}@{self.r.choice(_EMAIL_DOMAINS)}"

    # Formatted variants, as people write them.
    def formatted(self, kind: str) -> tuple[str, str]:
        """Return ``(text as written, normalised value)`` for a kind."""
        r = self.r
        if kind == "DNI":
            c = self.dni()
            return r.choice((c, c[:8] + "-" + c[8], c[:8] + " " + c[8].lower(), c.lower())), c
        if kind == "NIE":
            c = self.nie()
            return r.choice((c, f"{c[0]}-{c[1:8]}-{c[8]}", c.lower())), c
        if kind == "CIF":
            c = self.cif()
            return r.choice((c, f"{c[0]}-{c[1:]}")), c
        if kind == "NSS":
            c = self.nss()
            return r.choice((c, f"{c[:2]} {c[2:10]} {c[10:]}", f"{c[:2]}/{c[2:10]}/{c[10:]}")), c
        if kind == "IBAN":
            c = self.iban()
            return r.choice((c, " ".join(c[i : i + 4] for i in range(0, 24, 4)))), c
        if kind == "CCC":
            c = self.ccc()
            return r.choice(
                (c, f"{c[:4]}-{c[4:8]}-{c[8:10]}-{c[10:]}", " ".join(c[i : i + 4] for i in range(0, 20, 4)))
            ), c
        if kind == "CARD":
            c = self.card()
            if len(c) == 16:
                return r.choice((c, " ".join(c[i : i + 4] for i in range(0, 16, 4)))), c
            return r.choice((c, f"{c[:4]} {c[4:10]} {c[10:]}")), c
        if kind == "PHONE":
            c = self.phone()
            return r.choice(
                (
                    c,
                    f"+34 {c[:3]} {c[3:6]} {c[6:]}",
                    f"{c[:3]}.{c[3:5]}.{c[5:7]}.{c[7:]}",
                    f"{c[:2]} {c[2:5]} {c[5:7]} {c[7:]}",
                    "0034" + c,
                )
            ), c
        if kind == "PLATE":
            c = self.plate()
            return r.choice((c, f"{c[:4]} {c[4:]}")), c
        if kind == "EMAIL":
            c = self.email()
            return r.choice((c, c.upper())), c
        raise ValueError(kind)
