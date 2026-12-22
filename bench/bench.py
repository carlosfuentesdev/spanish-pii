"""Compare the C++ scanner with the pure-Python reference implementation.

Method (also in docs/benchmark.md):
* Synthetic cells generated with a fixed seed: 30 % hold one identifier as
  people write it, 20 % a sentence with an identifier, 50 % text with
  numbers but no identifier (amounts, dates, order codes).
* Both backends scan the same list; results are checked to be identical.
* Each measurement is repeated and the fastest run is kept, to reduce noise
  from the shared CI runner. Times include the Python call overhead, since
  that is what a user pays.
* "pseudonymize CSV" runs the whole pipeline (read, scan, HMAC, write) on a
  generated CSV file with each backend.

    python bench/bench.py --cells 200000 --out bench-results.json
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

import spanish_pii
from spanish_pii import Pseudonymizer, _backend, _pure, process_csv
from spanish_pii._synthetic import Synthetic

KINDS = list(_pure.KIND_NAMES)
FILLER = [
    "importe {a},{b} EUR pagado el {d}/{m}/2026",
    "pedido ORD-{n} enviado",
    "referencia {n} lote {a}",
    "sin incidencias",
    "llamada de {a} minutos, cliente satisfecho",
]


def make_cells(n: int, seed: int = 7) -> list[str]:
    s = Synthetic(seed)
    r = s.r
    cells: list[str] = []
    for _ in range(n):
        x = r.random()
        if x < 0.3:
            cells.append(s.formatted(r.choice(KINDS))[0])
        elif x < 0.5:
            ident = s.formatted(r.choice(KINDS))[0]
            cells.append(f"El cliente indicó {ident} para el trámite de ayer")
        else:
            cells.append(
                r.choice(FILLER).format(
                    a=r.randint(1, 999),
                    b=r.randint(10, 99),
                    d=r.randint(1, 28),
                    m=r.randint(1, 12),
                    n=r.randint(10**5, 10**7),
                )
            )
    return cells


def best_of(fn: Callable[[], object], repeat: int) -> float:
    best = float("inf")
    for _ in range(repeat):
        start = time.perf_counter()
        fn()
        best = min(best, time.perf_counter() - start)
    return best


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cells", type=int, default=200_000)
    ap.add_argument("--repeat", type=int, default=5)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    try:
        from spanish_pii import _core
    except ImportError:
        print("the C++ module is not available; nothing to compare", file=sys.stderr)
        return 1

    cells = make_cells(args.cells)
    megabytes = sum(len(c.encode()) for c in cells) / 1e6
    assert _core.scan_many(cells) == _pure.scan_many(cells), "backends disagree"
    matches = sum(len(m) for _, m in _core.scan_many(cells))

    rows: list[dict[str, object]] = []

    def record(name: str, py: float, cpp: float, size_mb: float) -> None:
        rows.append(
            {
                "benchmark": name,
                "python_s": round(py, 4),
                "cpp_s": round(cpp, 4),
                "python_mb_s": round(size_mb / py, 1),
                "cpp_mb_s": round(size_mb / cpp, 1),
                "speedup": round(py / cpp, 1),
            }
        )

    py = best_of(lambda: _pure.scan_many(cells), args.repeat)
    cpp = best_of(lambda: _core.scan_many(cells), args.repeat)
    record(f"scan {args.cells:,} cells", py, cpp, megabytes)

    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "in.csv"
        with open(src, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["a", "b", "c", "d"])
            for i in range(0, len(cells) - 3, 4):
                w.writerow(cells[i : i + 4])
        size = src.stat().st_size / 1e6
        key = b"benchmark-key-0123456789abcdef"

        def run(backend: str) -> float:
            module = _core if backend == "cpp" else _pure
            _backend.scan, _backend.scan_many = module.scan, module.scan_many
            return best_of(
                lambda: process_csv(src, Path(tmp) / f"out-{backend}.csv", Pseudonymizer(key)),
                max(1, args.repeat // 2),
            )

        py_csv, cpp_csv = run("python"), run("cpp")
        same = (Path(tmp) / "out-python.csv").read_bytes() == (Path(tmp) / "out-cpp.csv").read_bytes()
        assert same, "outputs differ"
        record(f"pseudonymize CSV ({size:.1f} MB)", py_csv, cpp_csv, size)

    meta = {
        "spanish_pii": spanish_pii.__version__,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu_count": os.cpu_count(),
        "cells": args.cells,
        "input_mb": round(megabytes, 2),
        "matches": matches,
        "repeat": args.repeat,
        "runner": os.environ.get("RUNNER_NAME", "local"),
    }
    lines = ["| benchmark | pure Python | C++ | speed-up |", "|---|---:|---:|---:|"]
    for r in rows:
        py_cell = f"{r['python_s']} s ({r['python_mb_s']} MB/s)"
        cpp_cell = f"{r['cpp_s']} s ({r['cpp_mb_s']} MB/s)"
        lines.append(f"| {r['benchmark']} | {py_cell} | {cpp_cell} | {r['speedup']}x |")
    table = "\n".join(lines)
    text = f"### spanish-pii benchmark\n\n{table}\n\n`{json.dumps(meta)}`\n"
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text)
    if args.out:
        args.out.write_text(json.dumps({"meta": meta, "results": rows}, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
