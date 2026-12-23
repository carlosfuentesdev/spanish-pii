# Benchmark: C++ scanner against pure Python

## Method

`bench/bench.py` runs in CI (workflow *Wheels*, job *benchmark*) on the
GitHub-hosted x86-64 runners for Linux, Windows and macOS, using the wheel built in
the same run and Python 3.13.

* **Data.** Synthetic cells generated with a fixed seed: 30 % hold one
  identifier as people write it, 20 % a sentence with an identifier, 50 %
  ordinary text with numbers but no identifier (amounts, dates, order
  codes). No real data.
* **Baseline.** The pure-Python scanner in `spanish_pii/_pure.py`: one
  compiled regular expression per kind, run with `re.finditer`, followed by
  the same validators, with a quick check that skips strings without digits
  or `@`. This is the implementation a Python developer would write.
* **Correctness first.** Before timing, the script checks that both
  scanners return identical results on the whole data set, and that both
  pipelines write byte-identical CSV files.
* **Timing.** Each measurement is repeated and the fastest run is kept, to
  reduce noise from the shared runners. Times include the Python call
  overhead, because that is what a user pays.
* **Two measurements.** *scan*: finding identifiers in a list of strings.
  *pseudonymize CSV*: the whole pipeline (read, scan, HMAC, write) on a CSV
  file made from the same cells.

Results are printed in the job summary and uploaded as `bench-*` artifacts.

## Results

Run of 23 December 2026 (commit 5a0d183, Python 3.13, 300,000 cells, 9.8 MB,
best of 5).

| Runner | Measurement | Pure Python | C++ | Speed-up |
|---|---|---:|---:|---:|
| Linux x86-64 | scan | 2.3 MB/s | 49.8 MB/s | 21.7x |
| Windows x86-64 | scan | 2.9 MB/s | 45.8 MB/s | 15.7x |
| macOS x86-64 | scan | 1.1 MB/s | 29.7 MB/s | 27.0x |
| Linux x86-64 | pseudonymize CSV | 1.8 MB/s | 7.5 MB/s | 4.1x |
| Windows x86-64 | pseudonymize CSV | 2.2 MB/s | 7.5 MB/s | 3.4x |
| macOS x86-64 | pseudonymize CSV | 0.9 MB/s | 3.4 MB/s | 3.7x |

The runners are shared and differ between runs: with the same scanner, an
earlier run the same day gave 15.0x and 3.9x on Linux, and 15.1x and 3.1x on
Windows. Read these figures as "about 15 times or more for the scan, 3 to 4
times for a whole file".

**Is the C++ worth it?** Yes: a whole file, which is what users run, takes
between a quarter and a third of the time. The rest of the pipeline (CSV
reading and writing, HMAC) is still Python and now takes most of the time.

The first C++ version made one pass per kind of identifier and scanned 7 to
10 times faster than Python. A single pass that chooses the detectors from
the first byte is what brought it to 15 or more.

## Larger files

In the same run, `scripts/e2e.py` installed each wheel in a clean environment
and ran the command line on 200,000 customers (28.1 MB) and 600,000 orders
(29.6 MB). Almost every row holds identifiers, so this is a demanding case:
2.1 million values are replaced.

| Check | Linux | Windows | macOS x86-64 |
|---|---:|---:|---:|
| customers.csv | 4.5 s (6.3 MB/s) | 5.0 s (5.6 MB/s) | 15.4 s (1.8 MB/s) |
| orders.csv | 5.5 s (5.4 MB/s) | 5.3 s (5.6 MB/s) | 23.4 s (1.3 MB/s) |
| Peak memory, customers | 67 MB | 67 MB | 62 MB |
| Peak memory, orders | 61 MB | 60 MB | 56 MB |
| Peak memory, customers with `--map` | 265 MB | 267 MB | 281 MB |
| Orders joined to the right customer afterwards | all 600,000 | all 600,000 | all 600,000 |

The macOS ARM and Linux ARM wheels pass the test suite, but they are not in
these tables: they have not been timed or run on the large files.
