from __future__ import annotations

import os
from types import ModuleType

import pytest
from hypothesis import HealthCheck, settings

from spanish_pii import _backend, _pure

settings.register_profile("default", max_examples=300, deadline=None)
settings.register_profile("wheels", max_examples=200, deadline=None)
settings.register_profile(
    "ci", max_examples=5000, deadline=None, suppress_health_check=[HealthCheck.too_slow]
)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "default"))

core: ModuleType | None
try:
    from spanish_pii import _core as core
except ImportError:
    core = None

BACKENDS: list[ModuleType] = [_pure] + ([core] if core is not None else [])


@pytest.fixture(params=BACKENDS, ids=lambda m: "cpp" if m is core else "python")
def engine(request: pytest.FixtureRequest) -> ModuleType:
    """A scanner module (pure Python or C++) with scan() and scan_many()."""
    module: ModuleType = request.param
    return module


@pytest.fixture(params=BACKENDS, ids=lambda m: "cpp" if m is core else "python")
def backend(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> str:
    """Run the public API on each available backend."""
    module: ModuleType = request.param
    monkeypatch.setattr(_backend, "scan", module.scan)
    monkeypatch.setattr(_backend, "scan_many", module.scan_many)
    return "cpp" if module is core else "python"
