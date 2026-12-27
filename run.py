"""Usage: python run.py --data <folder>"""
import argparse, secrets
from pathlib import Path
import duckdb
from clean import clean
from privacy import publish

QUESTION = """
WITH first_met AS (SELECT pid, min(start_date) AS d FROM safe.medications
                   WHERE generic_name LIKE '%metformin%' GROUP BY pid)
SELECT count(*) FROM first_met f JOIN safe.patients p USING (pid)
WHERE f.d >= p.adult_date
  AND EXISTS (SELECT 1 FROM safe.conditions c WHERE c.pid = f.pid AND c.code = '44054006')
  AND EXISTS (SELECT 1 FROM safe.observations o WHERE o.pid = f.pid
              AND o.code = '4548-4' AND o.value > 5.7 AND o.obs_date > f.d)
"""

def salt():
    """Secret kept locally so IDs stay stable between runs. Never committed."""
    path = Path(".salt")
    if not path.exists():
        path.write_text(secrets.token_hex(32))
    return path.read_text().strip()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", default="out/clean.duckdb")
    args = ap.parse_args()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.unlink(missing_ok=True)
    con = duckdb.connect()  # raw data with names stays in memory
    clean(con, args.data)
    publish(con, salt(), out)
    for row in con.execute("""SELECT table_name, action, reason, count(*) FROM audit
                              GROUP BY ALL ORDER BY ALL""").fetchall():
        print(*row, sep=" | ")
    n = con.execute(QUESTION).fetchone()[0]
    print("Research answer:", n if n >= 10 else "suppressed (<10)")

if __name__ == "__main__":
    main()
