"""Run one or more .sql files against the Supabase PostgreSQL database, in order.

    .venv\\Scripts\\python tools\\run_sql.py sql\\01_create_agency_platform.sql sql\\02_create_partner_board.sql

Each file runs as ONE transaction: if any statement fails, nothing from that file is kept.
The same files can also be pasted into the Supabase SQL Editor.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db  # noqa: E402


def run_file(path):
    """Run one .sql file as one transaction and print how long it took."""
    sql = Path(path).read_text(encoding="utf-8")
    started = time.perf_counter()
    with db.pg_tx() as conn:
        conn.execute(sql)
    print(f"OK  {path}  ({time.perf_counter() - started:.1f} s)")


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for path in sys.argv[1:]:
        run_file(path)


if __name__ == "__main__":
    main()
