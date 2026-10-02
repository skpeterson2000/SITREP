"""Where SITREP keeps things.

ROOT is the checkout. STATE is where runtime data (the item database, the
Bible texts, the reports and the log) lands: SITREP_STATE if set, otherwise
ROOT/data. Tests point SITREP_STATE at a temporary directory before importing
anything else, so nothing a test does can touch the operator's real reports.
"""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = Path(__file__).resolve().parent
STATE = Path(os.environ.get("SITREP_STATE") or ROOT / "data")


def ensure(sub=None):
    """Create STATE (or a subdirectory of it) and return the path."""
    path = STATE / sub if sub else STATE
    path.mkdir(parents=True, exist_ok=True)
    return path
