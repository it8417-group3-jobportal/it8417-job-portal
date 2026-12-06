"""
Flow 4 (MongoDB -> PostgreSQL): write each candidate's number of endorsements and likes,
which only exist in MongoDB, back into agency_platform.candidate (endorsement_count and
profile_likes). Only changed rows are updated, in one transaction. The dashboard button
"Sync counts to PostgreSQL" runs the same function.

    .venv\\Scripts\\python mongodb\\05_sync_back.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import profiles  # noqa: E402

if __name__ == "__main__":
    result = profiles.sync_counts_to_postgres()
    print(f"{result['profiles']} profiles read from MongoDB, {result['changed']} candidate row(s) updated in PostgreSQL.")
    print(f"PostgreSQL totals before: {result['before']}  after: {result['after']}")
