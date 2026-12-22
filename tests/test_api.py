"""Public API, files and command line, on both backends."""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path

import pytest

import spanish_pii
from spanish_pii import Kind, Pseudonymizer, find, process_csv, process_text, restore
from spanish_pii.cli import main
from spanish_pii.pseudonymize import TOKEN_PATTERN

KEY = b"0123456789abcdef0123456789abcdef"


def test_find(backend: str) -> None:
    matches = find("DNI 12345678Z, tel. +34 612 345 678")
    assert [(m.kind, m.text, m.value) for m in matches] == [
        (Kind.DNI, "12345678Z", "12345678Z"),
        (Kind.PHONE, "+34 612 345 678", "612345678"),
    ]
    assert find("12345678Z 612345678", kinds=["phone"])[0].kind is Kind.PHONE


def test_find_rejects_unknown_kind() -> None:
    with pytest.raises(ValueError, match="unknown kind"):
        find("x", kinds=["passport"])


def test_tokens_are_deterministic_and_keyed(backend: str) -> None:
    a = Pseudonymizer(KEY)
    b = Pseudonymizer(KEY)
    c = Pseudonymizer(b"another key of 16+ bytes")
    text = "12345678Z"
    assert a.text(text) == b.text(text)
    assert a.text(text) != c.text(text)
    assert TOKEN_PATTERN.fullmatch(a.text(text))


def test_written_forms_share_a_token(backend: str) -> None:
    pz = Pseudonymizer(KEY)
    forms = ["12345678Z", "12345678-z", "12345678 Z"]
    assert len({pz.text(f) for f in forms}) == 1
    phones = ["612345678", "+34 612 345 678", "0034612345678", "612.34.56.78"]
    assert len({pz.text(p) for p in phones}) == 1


def test_same_value_different_kind_differs() -> None:
    pz = Pseudonymizer(KEY)
    assert pz.token("DNI", "X") != pz.token("NIE", "X")


def test_redact_and_counts(backend: str) -> None:
    pz = Pseudonymizer(redact=True)
    out = pz.text("12345678Z, a@example.com y 612345678")
    assert out == "<DNI>, <EMAIL> y <PHONE>"
    assert pz.counts == {"DNI": 1, "EMAIL": 1, "PHONE": 1}


def test_key_rules() -> None:
    with pytest.raises(ValueError, match="key is required"):
        Pseudonymizer()
    with pytest.raises(ValueError, match="at least 16"):
        Pseudonymizer(b"short")
    with pytest.raises(ValueError, match="token_length"):
        Pseudonymizer(KEY, token_length=4)


def test_tokens_contain_no_identifiers(backend: str) -> None:
    pz = Pseudonymizer(KEY)
    text = " ".join(f"{n:08d}{'TRWAGMYFPDXBNJZSQVHLCKE'[n % 23]}" for n in range(0, 10_000_000, 99_991))
    out = pz.text(text)
    assert find(out) == []


def test_restore_roundtrip(backend: str) -> None:
    pz = Pseudonymizer(KEY, keep_map=True)
    out = pz.text("DNI 12345678-z y IBAN ES91 2100 0418 4502 0005 1332")
    assert restore(out, pz.mapping) == "DNI 12345678Z y IBAN ES9121000418450200051332"
    assert restore("<DNI_aaaaaaaaaaaaaaaa> <DNI>", pz.mapping) == "<DNI_aaaaaaaaaaaaaaaa> <DNI>"


def test_apply_column(backend: str) -> None:
    pz = Pseudonymizer(redact=True)
    assert pz.apply([None, "x", "12345678Z"]) == [None, "x", "<DNI>"]


def _write_csv(path: Path, rows: list[list[str]]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(rows)


def _read_csv(path: Path) -> list[list[str]]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.reader(f))


def test_csv_keeps_joins(tmp_path: Path, backend: str) -> None:
    _write_csv(
        tmp_path / "people.csv",
        [["id", "dni", "note"], ["1", "12345678Z", "tel 612345678"], ["2", "87654321X", ""]],
    )
    _write_csv(
        tmp_path / "orders.csv",
        [["order", "customer_dni"], ["a", "12345678-Z"], ["b", "87654321x"], ["c", "12345678Z"]],
    )
    pz = Pseudonymizer(KEY)
    r1 = process_csv(tmp_path / "people.csv", tmp_path / "p.csv", pz)
    r2 = process_csv(tmp_path / "orders.csv", tmp_path / "o.csv", pz, chunk_rows=1)
    people = _read_csv(tmp_path / "p.csv")
    orders = _read_csv(tmp_path / "o.csv")
    assert people[0] == ["id", "dni", "note"]
    assert people[1][0] == "1"
    assert people[1][2].startswith("tel <PHONE_")
    by_token = {row[1]: row[0] for row in people[1:]}
    assert [by_token[row[1]] for row in orders[1:]] == ["1", "2", "1"]
    assert r1.rows == 2
    assert r2.rows == 3
    assert r1.columns == {"dni": {"DNI": 2}, "note": {"PHONE": 1}}
    assert r2.totals == {"DNI": 3}


def test_csv_selected_columns_and_scan_only(tmp_path: Path, backend: str) -> None:
    _write_csv(tmp_path / "a.csv", [["a", "b"], ["12345678Z", "12345678Z"]])
    pz = Pseudonymizer(redact=True)
    process_csv(tmp_path / "a.csv", tmp_path / "b.csv", pz, columns=["b"])
    assert _read_csv(tmp_path / "b.csv")[1] == ["12345678Z", "<DNI>"]
    report = process_csv(tmp_path / "a.csv", None, None)
    assert report.totals == {"DNI": 2}
    with pytest.raises(ValueError, match="not in the header"):
        process_csv(tmp_path / "a.csv", tmp_path / "c.csv", pz, columns=["zz"])


def test_text_file(tmp_path: Path, backend: str) -> None:
    src = tmp_path / "in.txt"
    src.write_text("hola 12345678Z\nadiós a@example.com\n", encoding="utf-8")
    pz = Pseudonymizer(redact=True)
    report = process_text(src, tmp_path / "out.txt", pz, chunk_lines=1)
    assert (tmp_path / "out.txt").read_text(encoding="utf-8") == "hola <DNI>\nadiós <EMAIL>\n"
    assert report.rows == 2


def test_parquet(tmp_path: Path, backend: str) -> None:
    pa = pytest.importorskip("pyarrow")
    pq = pytest.importorskip("pyarrow.parquet")
    table = pa.table({"id": [1, 2, 3], "dni": ["12345678Z", None, "x"], "n": [1.5, 2.5, 3.5]})
    pq.write_table(table, tmp_path / "in.parquet")
    pz = Pseudonymizer(redact=True)
    report = spanish_pii.process_parquet(tmp_path / "in.parquet", tmp_path / "out.parquet", pz, batch_rows=2)
    out = pq.read_table(tmp_path / "out.parquet")
    assert out.schema == table.schema
    assert out.column("dni").to_pylist() == ["<DNI>", None, "x"]
    assert out.column("n").to_pylist() == [1.5, 2.5, 3.5]
    assert report.rows == 3
    assert report.totals == {"DNI": 1}


def test_cli_end_to_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _write_csv(tmp_path / "in.csv", [["dni", "email"], ["12345678Z", "Ana@Example.com"]])
    monkeypatch.setenv("SPANISH_PII_KEY", KEY.decode())
    assert main(["scan", str(tmp_path / "in.csv"), "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["totals"] == {"DNI": 1, "EMAIL": 1}
    args = ["pseudonymize", str(tmp_path / "in.csv"), "-o", str(tmp_path / "out.csv")]
    args += ["--map", str(tmp_path / "map.json"), "--report", str(tmp_path / "r.json")]
    assert main(args) == 0
    out = _read_csv(tmp_path / "out.csv")
    assert TOKEN_PATTERN.fullmatch(out[1][0])
    assert TOKEN_PATTERN.fullmatch(out[1][1])
    assert (
        main(
            [
                "restore",
                str(tmp_path / "out.csv"),
                "-o",
                str(tmp_path / "back.csv"),
                "--map",
                str(tmp_path / "map.json"),
            ]
        )
        == 0
    )
    assert _read_csv(tmp_path / "back.csv")[1] == ["12345678Z", "ana@example.com"]


def test_cli_requires_a_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SPANISH_PII_KEY", raising=False)
    (tmp_path / "in.txt").write_text("12345678Z", encoding="utf-8")
    with pytest.raises(SystemExit, match="no key"):
        main(["pseudonymize", str(tmp_path / "in.txt"), "-o", str(tmp_path / "o.txt")])
    assert main(["pseudonymize", str(tmp_path / "in.txt"), "-o", str(tmp_path / "o.txt"), "--redact"]) == 0
    assert (tmp_path / "o.txt").read_text(encoding="utf-8") == "<DNI>"


def test_cli_keygen(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["keygen"]) == 0
    assert len(bytes.fromhex(capsys.readouterr().out.strip())) == 32


def test_version_matches_metadata() -> None:
    from importlib.metadata import PackageNotFoundError, version

    try:
        assert version("spanish-pii") == spanish_pii.__version__
    except PackageNotFoundError:
        pytest.skip("package not installed")


def test_compiled_backend_when_required() -> None:
    if os.environ.get("SPANISH_PII_REQUIRE_CPP") == "1":
        assert spanish_pii.BACKEND == "cpp"
