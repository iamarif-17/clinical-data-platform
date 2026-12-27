# Mini Clinical Data Platform

Turns four raw clinical CSVs into a de-identified dataset that answers count queries only.

## Run
    python3 -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    python run.py --data /path/to/csv-folder   # build and answer the research question
    python check.py /path/to/csv-folder        # independent pandas cross-check
    python -m pytest -q                        # bad-input tests
    python -m uvicorn api:create_app --factory # API at http://127.0.0.1:8000/docs

## Layout
- `clean.py`: load, reject, fix, audit
- `privacy.py`: tokens, date shifting, output database
- `run.py`: one-command pipeline and research question
- `api.py`: counts with privacy guards
- `check.py`: independent cross-check of the answer
- `tests/`: bad-input and privacy tests
