"""End-to-end validation of an installed spanish-pii.

Run it outside the source tree, against a wheel installed in a clean
environment (CI does this on Linux, macOS and Windows, first with the built
wheels and again with the release downloaded from PyPI):

    python scripts/e2e.py --customers 200000 --orders 600000 --workdir /tmp/e2e

It generates two related synthetic tables, runs the command line on them,
and checks that:

1. the report counts exactly the identifiers that were planted;
2. nothing detectable is left in the output;
3. joins still work: every order points to the same customer through the
   pseudonymized identifier as it did through the original one, even when
   the identifier is written differently in each table;
4. the map restores the original values;
5. the Parquet path gives the same tokens as the CSV path;
6. peak memory stays flat (streaming), and how long each step took.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import subprocess
import sys
import threading
import time
from collections import Counter
from pathlib import Path

import spanish_pii
from spanish_pii import Pseudonymizer, find
from spanish_pii._synthetic import Synthetic

KEY = "e2e-key-not-secret-0123456789abcdef"
WORDS = ["pedido", "entregado", "cliente", "revisar", "factura"]
WORDS += ["enviar", "llamar", "mañana", "importe", "pendiente"]


def peak_memory_mb(cmd: list[str], env: dict[str, str]) -> tuple[float, float]:
    """Run cmd, return (seconds, peak resident memory in MB of the process)."""
    import psutil

    start = time.perf_counter()
    proc = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    ps = psutil.Process(proc.pid)
    peak = 0
    done = threading.Event()

    def poll() -> None:
        nonlocal peak
        while not done.is_set():
            try:
                # Include children: on Windows a venv's python.exe is a launcher
                # that runs the real interpreter as a child process.
                infos = [p.memory_info() for p in [ps, *ps.children(recursive=True)]]
            except psutil.Error:
                return
            peak = max(peak, sum(i.rss for i in infos), sum(getattr(i, "peak_wset", 0) for i in infos))
            time.sleep(0.02)

    t = threading.Thread(target=poll)
    t.start()
    out, err = proc.communicate()
    done.set()
    t.join()
    elapsed = time.perf_counter() - start
    if proc.returncode != 0:
        sys.stderr.write(out.decode() + err.decode())
        raise SystemExit(f"command failed: {' '.join(cmd)}")
    return elapsed, peak / 1e6


def generate(workdir: Path, customers: int, orders: int) -> tuple[dict[str, str], list[str], Counter[str]]:
    """Write customers.csv and orders.csv. Returns ground truth."""
    s = Synthetic(seed=20261222)
    r = s.r
    expected: Counter[str] = Counter()
    ids: dict[str, str] = {}  # customer_id -> canonical DNI/NIE
    written: list[tuple[str, str]] = []
    with open(workdir / "customers.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["customer_id", "id_number", "email", "phone", "iban", "notes", "city"])
        for i in range(customers):
            kind = "NIE" if r.random() < 0.2 else "DNI"
            text, canon = s.formatted(kind)
            cid = f"C{i:07d}"
            ids[cid] = canon
            written.append((cid, kind))
            email, _ = s.formatted("EMAIL")
            phone, _ = s.formatted("PHONE")
            iban, _ = s.formatted("IBAN")
            extra_kind = r.choice(["CARD", "NSS", "PLATE", "CIF", "CCC", None, None])
            note = " ".join(r.choice(WORDS) for _ in range(r.randint(2, 6)))
            if extra_kind:
                extra, _ = s.formatted(extra_kind)
                note = f"{note} {extra} {r.choice(WORDS)}"
                expected[extra_kind] += 1
            w.writerow([cid, text, email, phone, iban, note, r.choice(["Madrid", "Sevilla", "Vigo"])])
            expected.update([kind, "EMAIL", "PHONE", "IBAN"])
    order_customers: list[str] = []
    with open(workdir / "orders.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["order_id", "customer_id_number", "card", "amount"])
        cids = list(ids)
        for i in range(orders):
            cid = r.choice(cids)
            canon = ids[cid]
            # Write the same identifier differently from the customers table.
            forms = [canon, canon.lower(), f"{canon[:-1]}-{canon[-1]}"]
            card, _ = s.formatted("CARD")
            w.writerow([f"ORD-{i:08d}", r.choice(forms), card, f"{r.randint(1, 99999) / 100:.2f}"])
            order_customers.append(cid)
            expected.update([written[int(cid[1:])][1], "CARD"])
    return ids, order_customers, expected


def read_column(path: Path, column: str) -> list[str]:
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return [row[column] for row in reader]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--customers", type=int, default=100_000)
    ap.add_argument("--orders", type=int, default=300_000)
    ap.add_argument("--workdir", type=Path, required=True)
    ap.add_argument("--max-memory-mb", type=float, default=200.0)
    ap.add_argument("--expect-backend", default="cpp")
    args = ap.parse_args()
    work: Path = args.workdir
    work.mkdir(parents=True, exist_ok=True)
    results: dict[str, object] = {
        "spanish_pii": spanish_pii.__version__,
        "backend": spanish_pii.BACKEND,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "installed_from": str(Path(spanish_pii.__file__).parent),
    }
    assert args.expect_backend == spanish_pii.BACKEND, f"backend is {spanish_pii.BACKEND}"
    assert not str(Path(spanish_pii.__file__).resolve()).startswith(str(Path.cwd().resolve() / "src")), (
        "running against the source tree, not an installed package"
    )

    t0 = time.perf_counter()
    ids, order_customers, expected = generate(work, args.customers, args.orders)
    results["generate_s"] = round(time.perf_counter() - t0, 2)
    sizes = {p: (work / p).stat().st_size / 1e6 for p in ("customers.csv", "orders.csv")}
    results["input_mb"] = {k: round(v, 1) for k, v in sizes.items()}

    env = dict(os.environ, SPANISH_PII_KEY=KEY)
    exe = [sys.executable, "-m", "spanish_pii.cli"]
    totals: Counter[str] = Counter()
    for name in ("customers", "orders"):
        cmd = [*exe, "pseudonymize", str(work / f"{name}.csv"), "-o", str(work / f"{name}.out.csv")]
        cmd += ["--report", str(work / f"{name}.report.json")]
        seconds, peak = peak_memory_mb(cmd, env)
        report = json.loads((work / f"{name}.report.json").read_text(encoding="utf-8"))
        assert report["backend"] == args.expect_backend
        totals.update(report["totals"])
        results[f"{name}_seconds"] = round(seconds, 2)
        results[f"{name}_mb_per_s"] = round(sizes[f"{name}.csv"] / seconds, 1)
        results[f"{name}_peak_memory_mb"] = round(peak, 1)
        assert peak < args.max_memory_mb, f"{name}: peak memory {peak:.0f} MB"

    # 1. Exactly the planted identifiers were found.
    assert totals == expected, f"found {dict(totals)} expected {dict(expected)}"
    results["identifiers_replaced"] = sum(totals.values())

    # 2. Nothing detectable is left.
    for name in ("customers", "orders"):
        with open(work / f"{name}.out.csv", encoding="utf-8") as f:
            leftover = find(f.read())
        assert leftover == [], f"{name}: {len(leftover)} identifiers left, e.g. {leftover[0].kind}"

    # 3. Joins survive.
    out_ids = read_column(work / "customers.out.csv", "id_number")
    customer_ids = read_column(work / "customers.out.csv", "customer_id")
    by_token = dict(zip(out_ids, customer_ids, strict=True))
    assert len(by_token) == len(set(ids.values())), "token collision or inconsistent tokens"
    order_tokens = read_column(work / "orders.out.csv", "customer_id_number")
    resolved = [by_token[t] for t in order_tokens]
    # Two customers can draw the same random number; they then share a token,
    # so compare the underlying numbers rather than the customer ids.
    assert [ids[c] for c in resolved] == [ids[c] for c in order_customers]
    results["orders_joined"] = len(resolved)

    # 4. The map restores the originals.
    # Done in a separate run: the map grows with the number of distinct values,
    # so its memory is not flat, and it must not change the output.
    cmd = [*exe, "pseudonymize", str(work / "customers.csv"), "-o", str(work / "customers.mapped.csv")]
    _, map_peak = peak_memory_mb([*cmd, "--map", str(work / "customers.map.json")], env)
    results["customers_peak_memory_with_map_mb"] = round(map_peak, 1)
    assert (work / "customers.mapped.csv").read_bytes() == (work / "customers.out.csv").read_bytes()
    mapping = json.loads((work / "customers.map.json").read_text(encoding="utf-8"))
    restored = [spanish_pii.restore(t, mapping) for t in out_ids]
    assert restored == [ids[c] for c in customer_ids]

    # 5. Parquet gives the same tokens (when pyarrow is installed).
    try:
        import pyarrow.csv as pacsv
        import pyarrow.parquet as pq
    except ImportError:
        results["parquet"] = "skipped (pyarrow not installed)"
    else:
        pq.write_table(pacsv.read_csv(work / "customers.csv"), work / "customers.parquet")
        pz = Pseudonymizer(KEY)
        start = time.perf_counter()
        report = spanish_pii.process_parquet(work / "customers.parquet", work / "customers.out.parquet", pz)
        results["parquet_seconds"] = round(time.perf_counter() - start, 2)
        tokens = pq.read_table(work / "customers.out.parquet").column("id_number").to_pylist()
        assert tokens == out_ids
        assert report.rows == args.customers
        results["parquet"] = "same tokens as CSV"

    summary = "\n".join(f"| {k} | {v} |" for k, v in results.items())
    text = f"### spanish-pii end-to-end\n\n| check | value |\n|---|---|\n{summary}\n"
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text)
    (work / "e2e-results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print("end-to-end validation passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
