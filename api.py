"""Counts only. Run: uvicorn api:create_app --factory"""
import json, threading
from pathlib import Path
import duckdb
from fastapi import FastAPI, HTTPException, Query

MIN = 10
CODE = r"^[0-9-]{1,20}$"

def create_app(db="out/clean.duckdb", history="out/history.json"):
    app = FastAPI(title="Clinical counts")
    con = duckdb.connect(db, read_only=True)
    lock = threading.Lock()
    log = Path(history)
    everyone = {r[0] for r in con.execute("SELECT pid FROM patients").fetchall()}
    # Cohorts already revealed. "Everyone" counts as known, so near-complements are refused too.
    seen = [everyone] + ([set(x) for x in json.loads(log.read_text())] if log.exists() else [])

    def release(sql, params):
        with lock:
            cohort = {r[0] for r in con.execute(sql, params).fetchall()}
            if len(cohort) < MIN:
                raise HTTPException(403, "Refused: group is too small")
            if any(0 < len(cohort ^ old) < MIN for old in seen):
                raise HTTPException(403, "Refused: too close to an earlier result")
            if cohort not in seen:
                seen.append(cohort)
                log.write_text(json.dumps([sorted(s) for s in seen[1:]]))
            return {"patients": len(cohort)}

    @app.get("/count/diagnosis")
    def diagnosis(code: str = Query(pattern=CODE)):
        return release("SELECT DISTINCT pid FROM conditions WHERE code = ?", [code])

    @app.get("/count/drug")
    def drug(name: str = Query(min_length=4, max_length=60, pattern=r"^[A-Za-z][A-Za-z ]+$")):
        return release("SELECT DISTINCT pid FROM medications WHERE contains(generic_name, lower(?))", [name])

    @app.get("/count/lab")
    def lab(code: str = Query(pattern=CODE), above: float = Query(allow_inf_nan=False)):
        return release("SELECT DISTINCT pid FROM observations WHERE code = ? AND value > ?", [code, above])

    return app
