"""Put the repository root on sys.path so tests import app and ingest directly.

This lets `pytest` work on a fresh clone without an editable install, which
supports the WP-1 acceptance criterion that a new team member can clone the
repository and run the test suite quickly.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
