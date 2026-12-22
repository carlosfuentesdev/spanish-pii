"""Selects the scanner implementation.

The compiled C++ module is used when it is importable. Setting the
environment variable ``SPANISH_PII_BACKEND=python`` forces the pure-Python
reference implementation, which gives the same results more slowly.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable

from . import _pure

RawMatch = _pure.RawMatch
ScanFn = Callable[[str, int], list[RawMatch]]
ScanManyFn = Callable[[Iterable[str | None], int], list[tuple[int, list[RawMatch]]]]

scan: ScanFn
scan_many: ScanManyFn
NAME: str

if os.environ.get("SPANISH_PII_BACKEND", "").lower() == "python":
    scan, scan_many, NAME = _pure.scan, _pure.scan_many, "python"
else:
    try:
        from . import _core
    except ImportError:  # pragma: no cover - depends on how it was installed
        scan, scan_many, NAME = _pure.scan, _pure.scan_many, "python"
    else:
        if tuple(_core.KIND_NAMES) != _pure.KIND_NAMES:  # pragma: no cover
            raise ImportError("spanish_pii._core does not match this version of spanish_pii")
        scan, scan_many, NAME = _core.scan, _core.scan_many, "cpp"
