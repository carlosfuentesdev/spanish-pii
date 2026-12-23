# Changelog

This project follows [Semantic Versioning](https://semver.org/).

## 0.1.0 - 2026-12-23

First version.

- Detection of DNI, NIE, CIF, NSS, IBAN, CCC, cards, phones, plates and
  e-mails, with check digits where they exist.
- Keyed, deterministic pseudonyms (HMAC-SHA256) that keep joins across
  files; redaction mode; optional map to restore values.
- Streaming processing of CSV, Parquet and text files; JSON report.
- Command line: `scan`, `pseudonymize`, `restore`, `keygen`.
- Scanner in C++ (pybind11) with a pure-Python reference implementation
  that gives identical results.
