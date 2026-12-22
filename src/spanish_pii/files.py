"""Streaming processing of CSV, Parquet and plain-text files.

Files are read and written in chunks, so memory use does not grow with the
size of the file (except for :attr:`Pseudonymizer.mapping`, which grows with
the number of distinct identifiers when ``keep_map`` is on).
"""

from __future__ import annotations

import csv
import sys
from collections import Counter
from collections.abc import Iterator, Sequence
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Any

from . import _backend, _pure
from .detect import kind_from_index
from .pseudonymize import Pseudonymizer

__all__ = ["Report", "process_csv", "process_parquet", "process_text"]

PathLike = str | Path


@dataclass
class Report:
    """What was found. It contains counts only, never the values."""

    rows: int = 0
    columns: dict[str, Counter[str]] = field(default_factory=dict)

    @property
    def totals(self) -> Counter[str]:
        total: Counter[str] = Counter()
        for counts in self.columns.values():
            total.update(counts)
        return total

    def add(self, column: str, counts: Counter[str]) -> None:
        if counts:
            self.columns.setdefault(column, Counter()).update(counts)

    def to_dict(self) -> dict[str, Any]:
        return {
            "rows": self.rows,
            "totals": dict(sorted(self.totals.items())),
            "columns": {c: dict(sorted(n.items())) for c, n in self.columns.items()},
            "backend": _backend.NAME,
        }


def _count_only(items: Sequence[str | None], mask: int) -> Counter[str]:
    counts: Counter[str] = Counter()
    for _, matches in _backend.scan_many(items, mask):
        for m in matches:
            counts[kind_from_index(m[2]).value] += 1
    return counts


def _process(
    items: Sequence[str | None], pz: Pseudonymizer | None, mask: int
) -> tuple[list[str | None] | None, Counter[str]]:
    if pz is None:
        return None, _count_only(items, mask)
    return pz.apply_counted(items)


@contextmanager
def _open_text(path: PathLike, mode: str, encoding: str) -> Iterator[IO[str]]:
    if str(path) == "-":
        stream = sys.stdin if "r" in mode else sys.stdout
        yield stream
        return
    with open(path, mode, encoding=encoding, newline="") as f:
        yield f


def process_csv(
    src: PathLike,
    dst: PathLike | None,
    pseudonymizer: Pseudonymizer | None,
    *,
    columns: Sequence[str] | None = None,
    header: bool = True,
    delimiter: str = ",",
    encoding: str = "utf-8",
    chunk_rows: int = 10_000,
    mask: int | None = None,
) -> Report:
    """Scan (``pseudonymizer=None``) or pseudonymize a CSV file.

    ``columns`` restricts the work to those header names (or zero-based
    indexes as strings when ``header=False``). The header row is copied as is.
    """
    if pseudonymizer is not None and dst is None:
        raise ValueError("an output path is required to pseudonymize")
    scan_mask = (
        pseudonymizer.mask if pseudonymizer is not None else (mask if mask is not None else _pure.ALL_KINDS)
    )
    csv.field_size_limit(min(sys.maxsize, 2**31 - 1))
    report = Report()
    with _open_text(src, "r", encoding) as fin:
        reader = csv.reader(fin, delimiter=delimiter)
        names: list[str] = []
        writer = None
        with ExitStack() as stack:
            fout = stack.enter_context(_open_text(dst, "w", encoding)) if dst is not None else None
            if fout is not None:
                writer = csv.writer(fout, delimiter=delimiter, lineterminator="\n")
            if header:
                first = next(reader, None)
                if first is None:
                    return report
                names = list(first)
                if writer is not None:
                    writer.writerow(first)
            selected: list[int] | None = None
            if columns is not None:
                selected = []
                for c in columns:
                    if header:
                        if c not in names:
                            raise ValueError(f"column {c!r} is not in the header")
                        selected.append(names.index(c))
                    else:
                        selected.append(int(c))
            while True:
                chunk = [row for _, row in zip(range(chunk_rows), reader, strict=False)]
                if not chunk:
                    break
                report.rows += len(chunk)
                width = max(len(r) for r in chunk)
                for i in selected if selected is not None else range(width):
                    column: list[str | None] = [r[i] if i < len(r) else None for r in chunk]
                    new, counts = _process(column, pseudonymizer, scan_mask)
                    report.add(names[i] if i < len(names) else str(i), counts)
                    if new is not None:
                        for r, value in zip(chunk, new, strict=True):
                            if i < len(r) and value is not None:
                                r[i] = value
                if writer is not None:
                    writer.writerows(chunk)
    return report


def process_text(
    src: PathLike,
    dst: PathLike | None,
    pseudonymizer: Pseudonymizer | None,
    *,
    encoding: str = "utf-8",
    chunk_lines: int = 10_000,
    mask: int | None = None,
) -> Report:
    """Scan or pseudonymize a text file line by line."""
    if pseudonymizer is not None and dst is None:
        raise ValueError("an output path is required to pseudonymize")
    scan_mask = (
        pseudonymizer.mask if pseudonymizer is not None else (mask if mask is not None else _pure.ALL_KINDS)
    )
    report = Report()
    with _open_text(src, "r", encoding) as fin, ExitStack() as stack:
        fout = stack.enter_context(_open_text(dst, "w", encoding)) if dst is not None else None
        while True:
            lines: list[str | None] = [line for _, line in zip(range(chunk_lines), fin, strict=False)]
            if not lines:
                break
            report.rows += len(lines)
            new, counts = _process(lines, pseudonymizer, scan_mask)
            report.add("text", counts)
            if fout is not None and new is not None:
                fout.writelines(x for x in new if x is not None)
    return report


def process_parquet(
    src: PathLike,
    dst: PathLike | None,
    pseudonymizer: Pseudonymizer | None,
    *,
    columns: Sequence[str] | None = None,
    batch_rows: int = 65_536,
    mask: int | None = None,
) -> Report:
    """Scan or pseudonymize the string columns of a Parquet file.

    Needs ``pip install "spanish-pii[parquet]"``. Other columns and the schema
    are kept as they are.
    """
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise ImportError('Parquet support needs pyarrow: pip install "spanish-pii[parquet]"') from exc
    if pseudonymizer is not None and dst is None:
        raise ValueError("an output path is required to pseudonymize")
    scan_mask = (
        pseudonymizer.mask if pseudonymizer is not None else (mask if mask is not None else _pure.ALL_KINDS)
    )
    pf = pq.ParquetFile(str(src))
    schema = pf.schema_arrow
    string_cols = [f.name for f in schema if pa.types.is_string(f.type) or pa.types.is_large_string(f.type)]
    if columns is not None:
        missing = [c for c in columns if c not in schema.names]
        if missing:
            raise ValueError(f"columns not in the file: {', '.join(missing)}")
        not_text = [c for c in columns if c not in string_cols]
        if not_text:
            raise ValueError(f"columns are not text: {', '.join(not_text)}")
        targets = set(columns)
    else:
        targets = set(string_cols)
    report = Report()
    writer = pq.ParquetWriter(str(dst), schema) if dst is not None else None
    try:
        for batch in pf.iter_batches(batch_size=batch_rows):
            report.rows += batch.num_rows
            arrays = []
            for name, col in zip(batch.schema.names, batch.columns, strict=True):
                if name in targets:
                    values: list[str | None] = col.to_pylist()
                    new, counts = _process(values, pseudonymizer, scan_mask)
                    report.add(name, counts)
                    arrays.append(pa.array(new, type=col.type) if new is not None else col)
                else:
                    arrays.append(col)
            if writer is not None:
                writer.write_batch(pa.RecordBatch.from_arrays(arrays, schema=batch.schema))
    finally:
        if writer is not None:
            writer.close()
    return report
