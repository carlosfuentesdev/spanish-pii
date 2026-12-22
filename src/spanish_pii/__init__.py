"""Find and pseudonymize Spanish personal identifiers.

>>> from spanish_pii import find, Pseudonymizer
>>> [m.kind.value for m in find("NIE X1234567L, IBAN ES91 2100 0418 4502 0005 1332")]
['NIE', 'IBAN']
>>> Pseudonymizer(redact=True).text("Llama al 612 345 678")
'Llama al <PHONE>'
"""

from __future__ import annotations

__version__ = "0.1.0"

from . import _backend
from .detect import Kind, Match, find
from .files import Report, process_csv, process_parquet, process_text
from .pseudonymize import Pseudonymizer, restore

#: "cpp" when the compiled scanner is in use, "python" otherwise.
BACKEND = _backend.NAME

__all__ = [
    "BACKEND",
    "Kind",
    "Match",
    "Pseudonymizer",
    "Report",
    "__version__",
    "find",
    "process_csv",
    "process_parquet",
    "process_text",
    "restore",
]
