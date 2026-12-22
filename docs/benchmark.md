# Benchmark: C++ scanner against pure Python

## Method

`bench/bench.py` runs in CI (workflow *Wheels*, job *benchmark*) on the
GitHub-hosted runners for Linux, Windows and macOS, using the wheel built in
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

Pending the first run in CI.
