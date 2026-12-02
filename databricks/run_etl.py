"""
Run the PostgreSQL -> Databricks ETL from the command line (the same code as "Sync now").

    .venv\\Scripts\\python databricks\\run_etl.py --setup     first time: also creates the star schema
    .venv\\Scripts\\python databricks\\run_etl.py             later runs: only new and changed rows
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import etl  # noqa: E402

if __name__ == "__main__":
    result = etl.run_sync(setup="--setup" in sys.argv)
    sys.exit(0 if result["status"] == "ok" else 1)
