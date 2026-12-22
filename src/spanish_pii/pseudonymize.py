"""Replacing identifiers with keyed pseudonyms or with a redaction mark."""

from __future__ import annotations

import hashlib
import hmac
import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence

from . import _backend
from .detect import Kind, kind_from_index, kinds_mask

__all__ = ["MIN_KEY_BYTES", "TOKEN_PATTERN", "Pseudonymizer", "restore"]

MIN_KEY_BYTES = 16
_ALPHABET = "abcdefghijklmnop"  # 16 letters: 4 bits each, no digits
_CACHE_LIMIT = 100_000

#: Matches every token this package writes, e.g. ``<DNI_kfjamcpbgohdenli>``.
TOKEN_PATTERN = re.compile(r"<(" + "|".join(k.value for k in Kind) + r")(?:_([a-p]{8,32}))?>")


class Pseudonymizer:
    """Replaces identifiers in strings, columns and files.

    With a key (at least 16 bytes), each identifier becomes
    ``<KIND_xxxxxxxxxxxxxxxx>``, where the letters come from
    HMAC-SHA256(key, kind + normalised value). The same identifier gets the
    same token in every file processed with the same key, so tables can still
    be joined on it, and the token cannot be reversed without the key.

    With ``redact=True`` no key is needed and every identifier becomes
    ``<KIND>``.

    ``keep_map=True`` records ``token -> normalised value`` in :attr:`mapping`
    so the output can be restored later. That map is personal data: store it
    as carefully as the original.
    """

    def __init__(
        self,
        key: bytes | str | None = None,
        *,
        redact: bool = False,
        kinds: Iterable[Kind | str] | None = None,
        token_length: int = 16,
        keep_map: bool = False,
    ) -> None:
        if isinstance(key, str):
            key = key.encode("utf-8")
        if not redact:
            if key is None:
                raise ValueError("a key is required to pseudonymize; pass redact=True to only redact")
            if len(key) < MIN_KEY_BYTES:
                raise ValueError(f"the key must be at least {MIN_KEY_BYTES} bytes long")
        if not 8 <= token_length <= 32:
            raise ValueError("token_length must be between 8 and 32")
        if redact and keep_map:
            raise ValueError("keep_map has no effect with redact=True")
        self._key = key or b""
        self.redact = redact
        self.mask = kinds_mask(kinds)
        self.token_length = token_length
        self.keep_map = keep_map
        #: token -> normalised value, filled when ``keep_map`` is true.
        self.mapping: dict[str, str] = {}
        #: number of replacements per kind since this object was created.
        self.counts: Counter[str] = Counter()
        self._cache: dict[tuple[int, str], str] = {}

    def token(self, kind: Kind | str, value: str) -> str:
        """Token for an already normalised value, e.g. ``token("DNI", "12345678Z")``."""
        return self._token(kinds_mask([kind]).bit_length() - 1, value)

    def _token(self, kind: int, value: str) -> str:
        cached = self._cache.get((kind, value))
        if cached is not None:
            return cached
        name = kind_from_index(kind).value
        if self.redact:
            token = f"<{name}>"
        else:
            digest = hmac.new(self._key, f"{name}\x00{value}".encode(), hashlib.sha256).digest()
            letters = []
            for byte in digest:
                letters.append(_ALPHABET[byte >> 4])
                letters.append(_ALPHABET[byte & 15])
            token = f"<{name}_{''.join(letters[: self.token_length])}>"
            if self.keep_map:
                self.mapping[token] = value
        if len(self._cache) >= _CACHE_LIMIT:
            self._cache.clear()
        self._cache[(kind, value)] = token
        return token

    def _replace(self, text: str, matches: list[tuple[int, int, int, str]], counts: Counter[str]) -> str:
        parts: list[str] = []
        pos = 0
        for start, end, kind, value in matches:
            parts.append(text[pos:start])
            parts.append(self._token(kind, value))
            counts[kind_from_index(kind).value] += 1
            pos = end
        parts.append(text[pos:])
        return "".join(parts)

    def apply_counted(self, items: Sequence[str | None]) -> tuple[list[str | None], Counter[str]]:
        """Like :meth:`apply`, also returning the replacements made per kind."""
        out = list(items)
        counts: Counter[str] = Counter()
        for index, matches in _backend.scan_many(items, self.mask):
            text = items[index]
            assert text is not None
            out[index] = self._replace(text, matches, counts)
        self.counts.update(counts)
        return out, counts

    def apply(self, items: Sequence[str | None]) -> list[str | None]:
        """Pseudonymize every string of a column; ``None`` is left as is."""
        return self.apply_counted(items)[0]

    def text(self, text: str) -> str:
        """Pseudonymize one string."""
        counts: Counter[str] = Counter()
        out = self._replace(text, _backend.scan(text, self.mask), counts)
        self.counts.update(counts)
        return out


def restore(text: str, mapping: Mapping[str, str]) -> str:
    """Put back the normalised values of the tokens found in ``mapping``.

    Tokens that are not in the map, and redaction marks, are left unchanged.
    """
    return TOKEN_PATTERN.sub(lambda m: mapping.get(m.group(0), m.group(0)), text)
