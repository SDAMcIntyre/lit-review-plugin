"""Stop with a clear message when a required package is missing from this Python."""

from __future__ import annotations

import importlib.util
import sys


def require(*modules: str) -> None:
    missing = [m for m in modules if importlib.util.find_spec(m) is None]
    if missing:
        sys.exit(f"This Python ({sys.executable}) does not have: {', '.join(missing)}.\n"
                 "Either run the script with the Python you installed the packages into (e.g. your conda "
                 "environment's python - check with `which python3`), or install them into this one:\n"
                 f"    {sys.executable} -m pip install -r lit-review/scripts/requirements.txt")
