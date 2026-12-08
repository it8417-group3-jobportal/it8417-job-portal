"""Shared test set-up: makes the project folder importable and offers skip markers for live tests."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import db  # noqa: E402


def platform_ready(name):
    """True when the platform's settings are filled in; otherwise its live tests are skipped."""
    return not db.settings_problems(name)


needs_supabase = pytest.mark.skipif(not platform_ready("supabase"), reason="Supabase settings not filled in")
needs_databricks = pytest.mark.skipif(not platform_ready("databricks"), reason="Databricks settings not filled in")
needs_mongodb = pytest.mark.skipif(not platform_ready("mongodb"), reason="MongoDB settings not filled in")
