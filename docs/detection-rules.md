# Detection rules

Both scanners (C++ in `src/cpp/scanner.cpp`, Python in
`src/spanish_pii/_pure.py`) implement exactly these rules, and the test
suite checks on random input that they agree.

## How a match is found

* Matching is done on ASCII characters. Any other character (accented
  letters, `ñ`, non-breaking spaces...) counts as a separator.
* A candidate must not touch another ASCII letter or digit on either side:
  `12345678Z` is found, `A12345678Z` and `12345678Z1` are not.
* Each kind has one pattern (below). When the pattern matches, the
  normalised value is checked; if the check fails the text is skipped.
* When matches of different kinds overlap, the one that starts first wins;
  then the longer one; then the kind listed first in the table.

## Kinds

| Kind | Written forms accepted | Check | Source of the check |
| --- | --- | --- | --- |
| `DNI` | `12345678Z`, `12345678-Z`, `12345678 z` | letter = `TRWAGMYFPDXBNJZSQVHLCKE`[n mod 23] | Ministry of the Interior; same as python-stdnum `es.dni` |
| `NIE` | `X1234567L`, `X-1234567-L` | X/Y/Z read as 0/1/2, then the DNI letter | python-stdnum `es.nie` |
| `CIF` | `B12345674`, `B-1234567D` | Luhn check digit over the 7 digits, written as a digit or as `JABCDEFGHI`[d] | python-stdnum `es.cif` (accepts both forms for every entity letter) |
| `NSS` | `281234567840`, `28 12345678 40`, `28/12345678/40` | control = (province·10⁷ + number) mod 97 if number < 10⁷, else (first 10 digits) mod 97 | Rule used by published validators; **not confirmed against official TGSS documentation** |
| `IBAN` | `ES91 2100 0418 4502 0005 1332`, contiguous, either case | ISO 13616 mod 97 = 1, and the inner CCC check digits | python-stdnum `es.iban` |
| `CCC` | 20 digits, `4-4-2-10` or five groups of four | two check digits, weights 1,2,4,8,5,10,9,7,3,6 mod 11 | python-stdnum `es.ccc` |
| `CARD` | 13–19 digits, `4-4-4-4` or `4-6-5` | Luhn, first digit 2–6 | ISO/IEC 7812 |
| `PHONE` | `612345678`, `612 345 678`, `612 34 56 78`, `91 234 56 78`, `912.34.56.78`, with or without `+34`/`0034` | first digit 6, 7, 8 or 9 (format only) | National numbering plan |
| `PLATE` | `1234 BCD`, `1234-BCD`, upper case | three consonants without Ñ or Q (format only) | Current format since 2000 |
| `EMAIL` | `name@domain.tld` | domain labels and a 2+ letter TLD (format only) | — |

Phone, plate and e-mail have no check digit, so they are matched by format
alone and will produce more false positives than the other kinds. Use
`--kinds` to leave them out.

## Normalised values

The value that is hashed, and that `restore` writes back, is the identifier
without separators and in upper case (`12345678Z`, `ES9121000418450200051332`);
phones without the prefix (`612345678`); e-mails in lower case. That is why
`12345678-z` in one file and `12345678Z` in another get the same token.
