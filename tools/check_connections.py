"""Check that the three cloud connections in .streamlit/secrets.toml work.

Run from the project folder:
    .venv\\Scripts\\python tools\\check_connections.py              (all platforms)
    .venv\\Scripts\\python tools\\check_connections.py databricks   (one platform)

It only runs harmless read-only checks and never prints a password or token.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # so "app" can be imported

from app import db  # noqa: E402


def main():
    wanted = sys.argv[1:] or list(db.CHECKS)
    failed = 0
    for name in wanted:
        ok, message, ms = db.check(name)
        print(f"[{name}] {'OK' if ok else 'FAILED'} ({ms:.0f} ms)  {message}")
        failed += 0 if ok else 1
    print("\nAll checked connections work." if failed == 0 else f"\n{failed} platform(s) not ready yet.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
