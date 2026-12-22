"""Property-based comparison of the C++ scanner with the Python reference.

Both implementations must return exactly the same matches for any input.
The generated strings mix valid identifiers (in every written form), near
misses and noise built from the characters the patterns care about.
"""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from spanish_pii import _pure
from spanish_pii._synthetic import Synthetic

from .conftest import core

pytestmark = pytest.mark.skipif(core is None, reason="C++ module not built")

NOISE = "0123456789 -./@+_%XYZESBCDFxyzesab\u00f1\u00e9\u00a0\n"
KINDS = list(_pure.KIND_NAMES)


@st.composite
def identifier(draw: st.DrawFn) -> str:
    s = Synthetic(draw(st.integers(0, 2**32)))
    text, _ = s.formatted(draw(st.sampled_from(KINDS)))
    if draw(st.booleans()):
        # Corrupt one character to produce near misses.
        i = draw(st.integers(0, len(text) - 1))
        text = text[:i] + draw(st.sampled_from(NOISE)) + text[i + 1 :]
    return text


pieces = st.one_of(identifier(), st.text(alphabet=NOISE, max_size=12), st.text(max_size=4))
documents = st.lists(pieces, max_size=12).map("".join)


@given(documents, st.integers(0, _pure.ALL_KINDS))
def test_same_matches(text: str, mask: int) -> None:
    assert core is not None
    assert core.scan(text, mask) == _pure.scan(text, mask)


@given(st.text())
def test_same_matches_on_any_unicode(text: str) -> None:
    assert core is not None
    assert core.scan(text) == _pure.scan(text)


@given(st.lists(st.one_of(st.none(), documents), max_size=20))
def test_same_batches(items: list[str | None]) -> None:
    assert core is not None
    assert core.scan_many(items) == _pure.scan_many(items)


@given(documents)
def test_spans_are_sorted_disjoint_and_in_bounds(text: str) -> None:
    assert core is not None
    last = 0
    for start, end, kind, _ in core.scan(text):
        assert last <= start < end <= len(text)
        assert 0 <= kind < len(KINDS)
        last = end
