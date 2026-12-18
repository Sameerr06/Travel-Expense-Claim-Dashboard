"""Shared pytest setup for the regression suites (first written on Day 16).

The tests run against the repository they live in. To test another checkout,
set TRAVEL_APP_ROOT to its root folder (the one that contains backend/ and frontend/).

Safety: before the backend is imported, the Supabase settings are replaced with
values that cannot reach any real project, and outbound network connections are
blocked for every test except connections to this machine.
"""

import os
import socket
import sys
from pathlib import Path

import pytest

APP_ROOT_ENV = "TRAVEL_APP_ROOT"


def _app_root() -> Path:
    # Default: the repository these tests live in (tests/regression -> repo root).
    raw = os.environ.get(APP_ROOT_ENV, "").strip()
    root = Path(raw).resolve() if raw else Path(__file__).resolve().parents[2]
    if not any((root / name / "main.py").is_file() for name in ("backend", "Backend")):
        raise pytest.UsageError(f"{root} does not contain backend/main.py")
    return root


def _child(root: Path, name: str) -> Path:
    # Older revisions tracked Backend/ and Frontend/ with capitals; Linux CI is
    # case-sensitive, so accept either spelling.
    for candidate in (name, name.capitalize()):
        if (root / candidate).is_dir():
            return root / candidate
    raise pytest.UsageError(f"{root} has no {name}/ folder")


APP_ROOT = _app_root()
BACKEND_DIR = _child(APP_ROOT, "backend")
FRONTEND_DIR = _child(APP_ROOT, "frontend")  # the web root: index.html, src/, config.js

BROWSER_ORIGIN = "http://127.0.0.1:5516"

# Never let the backend read the real project from backend/.env during tests.
# load_dotenv() does not override variables that are already set.
os.environ["SUPABASE_URL"] = "http://supabase.invalid"
os.environ["SUPABASE_ANON_KEY"] = "test-anon-key-not-a-secret"
os.environ["ALLOWED_ORIGIN"] = BROWSER_ORIGIN

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
_real_connect = socket.socket.connect


def _guarded_connect(sock, address):
    host = address[0] if isinstance(address, tuple) else address
    if host not in _LOCAL_HOSTS:
        raise RuntimeError(f"Test tried to open a network connection to {host!r}")
    return _real_connect(sock, address)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Expose each phase's result (item.rep_call) so fixtures can save failure traces."""
    outcome = yield
    report = outcome.get_result()
    setattr(item, f"rep_{report.when}", report)


@pytest.fixture(autouse=True)
def block_external_network(request, monkeypatch):
    """Fail any test that tries to reach a host other than this machine.

    The opt-in live suite is the only exception: it talks to a dedicated test
    Supabase project on purpose.
    """
    if request.node.get_closest_marker("live"):
        yield
        return
    monkeypatch.setattr(socket.socket, "connect", _guarded_connect)
    yield
