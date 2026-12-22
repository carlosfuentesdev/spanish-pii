# Why this package exists, and what v0.1 covers

Written on 22 December 2026, before the first line of code.

## The problem

Before a table or a document goes to a language model, to a contractor or
to a test environment, the Spanish identifiers in it (DNI, NIE, IBAN,
Social Security numbers, phones...) usually have to be replaced. Two
requirements make this harder than a search-and-replace:

1. **Precision.** "Any eight digits and a letter" also matches order codes
   and references. Spanish identifiers have check digits; using them removes
   most false positives.
2. **Joins.** If the same person appears in several tables, the replacement
   must be the same everywhere, or the data can no longer be analysed.
   Random masks break that; a keyed hash keeps it without being reversible.

## What already exists (checked on 22-12-2026)

| Tool | Spanish identifiers | Tables | Notes |
| --- | --- | --- | --- |
| Microsoft Presidio | NIF (DNI) and NIE, plus generic IBAN, card, phone, e-mail | `presidio-structured` (0.0.x) | General framework built around spaCy models; per-string analysis. |
| oblitus (formerly data-anonymizer) | DNI and NIE among ~30 identifiers, mostly Brazilian | CSV, Parquet, chunked | Broad anonymization toolkit; Spain is a small part. |
| safe-table, pseudonymize | none specific to Spain | CSV / JSON | Deterministic HMAC pseudonyms, no Spanish validators. |
| DataFog | regex-based, no Spanish check digits | text | Focus on speed of generic patterns. |
| python-stdnum | validators for DNI, NIE, CIF, CCC, IBAN... | no | Validates a given string; does not find identifiers in text. |
| Small GitHub projects | DNI/NIE/IBAN | varies | Prototypes, unpublished or unmaintained. |

## The gap

No published, maintained package combines, for Spain:

* the full set of common identifiers with their check digits: DNI, NIE,
  CIF, Social Security number (NSS), IBAN, the old 20-digit account number
  (CCC), cards, phones, plates and e-mails;
* detection inside free text and inside table cells, as people actually
  write them (with spaces, hyphens, lower case, +34 prefixes);
* deterministic keyed pseudonyms that keep joins across files, even when
  one table writes `12345678Z` and another `12345678-z`;
* streaming over large CSV and Parquet files with flat memory.

## Scope of v0.1

* Library, command line (`scan`, `pseudonymize`, `restore`, `keygen`) and a
  JSON report with counts only.
* Scanner written twice: in C++ (pybind11) and in pure Python with regular
  expressions. Both must return identical results; property-based tests
  compare them on random input. The C++ scanner stays only if it is
  measurably faster on realistic data (see `docs/benchmark.md`).
* Wheels for Linux, macOS and Windows; publication with Trusted Publishing
  and attestations.

## Out of scope, on purpose

* **Names, addresses and other free-text personal data.** They cannot be
  found reliably without a language model; mixing that in would make the
  results unpredictable. Use Presidio or a NER model for those.
* **Anonymization.** Replacing identifiers is pseudonymization under the
  GDPR: the output is still personal data, and the remaining columns may
  identify people on their own.
* **An MCP server.** It would add a dependency and a surface without adding
  capability over the command line.
