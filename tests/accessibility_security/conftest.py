"""The accessibility_security checks (Day 17) reuse the regression suite's setup (Day 16).

The Day 16 conftest (safe fake Supabase settings, the outbound-network block,
failure reporting) and its support/ package (fixtures, SQLite test database,
app wiring, local servers) are loaded from ../regression, so every suite
test the same application code in the same isolated way.

TRAVEL_APP_ROOT defaults to this repository; set it only to test another checkout.
"""

import importlib.util
import sys
from pathlib import Path

DAY16_TESTS = Path(__file__).resolve().parents[1] / "regression"
if str(DAY16_TESTS) not in sys.path:
    sys.path.insert(0, str(DAY16_TESTS))

_spec = importlib.util.spec_from_file_location("day16_conftest", DAY16_TESTS / "conftest.py")
day16 = importlib.util.module_from_spec(_spec)
sys.modules["day16_conftest"] = day16
_spec.loader.exec_module(day16)

# Re-export the Day 16 hook and autouse fixture so pytest applies them here too.
pytest_runtest_makereport = day16.pytest_runtest_makereport
block_external_network = day16.block_external_network

FRONTEND_DIR = day16.FRONTEND_DIR
BROWSER_ORIGIN = day16.BROWSER_ORIGIN
