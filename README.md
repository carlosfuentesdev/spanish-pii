<div align="center">

# 🪪 spanish-pii

**Find and pseudonymize Spanish personal identifiers in CSV, Parquet and text,
before the data goes to a language model, a contractor or a test environment.**
DNI, NIE, CIF, Social Security numbers, IBAN, bank accounts, cards, phones,
plates and e-mails, checked with their control digits. The same person gets
the same token in every file, so tables can still be joined.

[Quick start](#quick-start) · [CLI](#command-line) · [Library](#library) · [What it finds](#what-it-finds) · [Performance](#performance) · [Limitations](#limitations) · [Español](https://github.com/carlosfuentesdev/spanish-pii/blob/main/README.es.md)

</div>

```
customers.csv                                   customers.out.csv
id_number,email,notes                           id_number,email,notes
12345678Z,ana@example.com,tel +34 612 345 678 ─►  <DNI_lgeedckkffpdbndh>,<EMAIL_eggpabngbnilkblk>,tel <PHONE_ahjgakpcalbpkfeh>

orders.csv                                      orders.out.csv
order,customer                                  order,customer
A-1,12345678-z                              ─►  A-1,<DNI_lgeedckkffpdbndh>      ← same token: the join still works
```

<sub>Tokens shown for the key `example key - do not use it`; a test checks them.</sub>

## Why

Spanish identifiers carry check digits, and most tools ignore them: "eight
digits and a letter" also matches order codes, and a regex alone cannot tell
an IBAN from a random number. spanish-pii validates every candidate (mod 23
for DNI and NIE, mod 97 for IBAN and NSS, Luhn for cards and CIF, mod 11 for
bank accounts), accepts the ways people actually write them (`12345678-z`,
`ES91 2100 0418...`, `+34 612 345 678`), and replaces them with keyed
pseudonyms that stay consistent across files.

It runs locally, has no runtime dependencies (Parquet support is optional)
and sends nothing anywhere.

## Quick start

```bash
pip install spanish-pii                # add [parquet] for Parquet files
spanish-pii keygen > key.txt           # 32 random bytes; keep it secret
spanish-pii scan customers.csv         # counts only, changes nothing
spanish-pii pseudonymize customers.csv -o customers.out.csv --key-file key.txt
spanish-pii pseudonymize orders.csv    -o orders.out.csv    --key-file key.txt
```

## Command line

| Command | What it does |
| --- | --- |
| `scan FILE` | Counts identifiers per column and kind. Prints no values. `--json` for a machine-readable report. |
| `pseudonymize FILE -o OUT` | Replaces identifiers with `<KIND_token>`. Key from `--key-file` or the `SPANISH_PII_KEY` variable (never as an argument, so it stays out of shell history). |
| `pseudonymize FILE -o OUT --redact` | Replaces with `<KIND>`; no key, no way back. |
| `pseudonymize ... --map map.json` | Also writes `token → value`, so the output can be restored. The map is personal data. |
| `restore FILE -o OUT --map map.json` | Puts the values back. |
| `keygen` | Prints a new random key. |

Common options: `--kinds DNI,NIE,IBAN` to choose what to look for,
`--columns` to limit the columns, `--format csv|parquet|text` (detected from
the extension by default), `--delimiter`, `--no-header`, `--encoding`.

Files are processed in chunks, so memory does not grow with the file size.
The exception is `--map`, which keeps every distinct value in memory until the
end.

## Library

```python
from spanish_pii import find, Pseudonymizer, process_csv

find("Mi DNI es 12345678-z y mi móvil 612 345 678")
# [Match(kind=<Kind.DNI>, start=10, end=20, text='12345678-z', value='12345678Z'),
#  Match(kind=<Kind.PHONE>, start=32, end=43, text='612 345 678', value='612345678')]

pz = Pseudonymizer(key=open("key.txt", "rb").read().strip())
pz.text("Transferencia desde ES91 2100 0418 4502 0005 1332")
# 'Transferencia desde <IBAN_...>'

report = process_csv("customers.csv", "customers.out.csv", pz, columns=["id_number", "notes"])
report.to_dict()  # {'rows': ..., 'totals': {'DNI': ..., 'PHONE': ...}, 'columns': {...}}
```

`spanish_pii.validators` exposes the check-digit functions on their own
(`is_valid_dni`, `is_valid_iban_es`, ...).

## What it finds

| Kind | Example | Check |
| --- | --- | --- |
| `DNI` | `12345678Z`, `12345678-z` | letter = number mod 23 |
| `NIE` | `X1234567L` | as DNI, X/Y/Z read as 0/1/2 |
| `CIF` | `B12345674`, `B1234567D` | Luhn digit, as a digit or a letter |
| `NSS` | `28 12345678 40` | mod 97 (rule from published validators, see below) |
| `IBAN` | `ES91 2100 0418 4502 0005 1332` | mod 97 and the inner account check |
| `CCC` | `2100 0418 45 0200051332` | two mod-11 check digits |
| `CARD` | `4111 1111 1111 1111` | Luhn |
| `PHONE` | `+34 612 345 678`, `91 234 56 78` | format only |
| `PLATE` | `1234 BCD` | format only |
| `EMAIL` | `ana@example.com` | format only |

The exact rules, the written forms accepted and the source of each check are
in [docs/detection-rules.md](https://github.com/carlosfuentesdev/spanish-pii/blob/main/docs/detection-rules.md).

### How the tokens work

`<DNI_lgeedckkffpdbndh>`: the letters are the first 64 bits of
HMAC-SHA256(key, kind + normalised value), written with 16 letters so a
token can never look like an identifier itself. Without the key a token
cannot be linked back to the value, and different keys give unrelated
tokens. Values are normalised first, so `12345678-z` and `12345678Z`, or
`+34 612 345 678` and `612345678`, get the same token.

## Performance

The scanner is written twice: in C++ (through pybind11) and in pure Python
with regular expressions. Both give identical results, which the tests check
on random input; the C++ one is used when the compiled module is available.
Measured in CI on GitHub-hosted runners, with synthetic data:

| 9.8 MB of cells | Linux | Windows | macOS (Intel) |
|---|---:|---:|---:|
| Scan, C++ against pure Python | 21.7x | 15.7x | 27.0x |
| Whole CSV file, C++ against pure Python | 4.1x | 3.4x | 3.7x |
| Whole CSV file, speed with C++ | 7.5 MB/s | 7.5 MB/s | 3.4 MB/s |

The gain on whole files is smaller because reading, writing and the HMAC stay
in Python. Peak memory was 62 to 67 MB for a 28 MB CSV of 200,000 rows, and
265 to 281 MB when also writing the map. Method and full results:
[docs/benchmark.md](https://github.com/carlosfuentesdev/spanish-pii/blob/main/docs/benchmark.md).

## Limitations

- **This is pseudonymization, not anonymization.** Under the GDPR the output
  is still personal data: the key (or the map) can link it back, and the
  remaining columns (dates, postcodes, amounts) may identify people on their
  own. Using this package does not by itself make any processing lawful.
- **Names, addresses and other free text are not detected.** That needs a
  language model; use a tool such as Presidio for it.
- **Phones, plates and e-mails have no check digit**, so they are matched by
  format and can produce false positives. Leave them out with `--kinds`.
- **The NSS check** follows the rule used by published validators; I could
  not confirm it against official documentation of the Social Security
  Treasury.
- **A valid check digit does not mean an identifier exists.** And a number
  written in an unusual way (other separators, split across lines) is missed.
- Only the current plate format (`1234 BCD`) and Spanish IBANs are covered.

## Development

```bash
pip install -e ".[test,parquet]"     # builds the C++ module with your compiler
pytest                                 # unit, property-based and differential tests
SPANISH_PII_BACKEND=python pytest      # force the pure-Python scanner
```

CI runs the tests on Linux, macOS and Windows, builds wheels with
cibuildwheel, runs the C++ code under AddressSanitizer and
UndefinedBehaviorSanitizer and fuzzes it with libFuzzer, and validates the
built wheels end to end on generated data (`scripts/e2e.py`). Every value in
the tests is synthetic. A project report in Spanish is available
[as a PDF](https://github.com/carlosfuentesdev/spanish-pii/blob/main/docs/memoria/memoria.pdf). Why this package exists and what was left out is in
[docs/decision.md](https://github.com/carlosfuentesdev/spanish-pii/blob/main/docs/decision.md).

## License

MIT, © Carlos Fuentes Navarro. Part of [Then Apply](https://thenapply.dev).
