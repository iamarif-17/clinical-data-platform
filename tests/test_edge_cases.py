"""Boundaries of the research question, and messy folders. All data is made up."""
import duckdb, pytest
from clean import InputError, clean, report
from privacy import publish
from run import QUESTION

HEADERS = {
    "patients": "Id,BIRTHDATE,DEATHDATE,SSN,DRIVERS,PASSPORT,FIRST,LAST,ADDRESS,CITY,ZIP,GENDER",
    "conditions": "START,STOP,PATIENT,CODE,DESCRIPTION",
    "medications": "START,STOP,PATIENT,CODE,DESCRIPTION",
    "observations": "DATE,PATIENT,CODE,DESCRIPTION,VALUE,UNITS,TYPE"}

def build(folder, born="1960-01-01", started="2001-01-01", tested="2002-01-01",
          value="6.5", drug="Metformin hydrochloride 500 MG Oral Tablet", salt="s"):
    rows = {
        "patients": f"a,{born},,1,2,3,F,L,Road,Town,1,M",
        "conditions": "2000-01-01,,a,44054006,Diabetes",
        "medications": f"{started}T23:59:59Z,,a,1,{drug}",
        "observations": f"{tested}T00:00:00Z,a,4548-4,HbA1c,{value},%,numeric"}
    for name, header in HEADERS.items():
        (folder / f"{name}.csv").write_text(f"{header}\n{rows[name]}\n")
    con = duckdb.connect()
    clean(con, folder)
    publish(con, salt, str(folder / f"{salt}.duckdb"))
    return con

def answer(con):
    return con.execute(QUESTION).fetchone()[0]

@pytest.mark.parametrize("change, expected", [
    ({}, 1),
    ({"born": "1983-01-01"}, 1),        # 18th birthday is the start date
    ({"born": "1983-01-02"}, 0),        # one day short of 18
    ({"tested": "2001-01-01"}, 0),      # same day does not count
    ({"tested": "2001-01-02"}, 1),
    ({"value": "5.7"}, 0),              # must be above 5.7
    ({"value": "5.71"}, 1),
    ({"drug": "sitagliptin 50 MG / metformin hydrochloride 500 MG Oral Tablet"}, 1),
    ({"drug": "lisinopril 10 MG Oral Tablet"}, 0),
])
def test_question_boundaries(tmp_path, change, expected):
    assert answer(build(tmp_path, **change)) == expected

@pytest.mark.parametrize("salt", [f"salt{i}" for i in range(8)])
def test_date_shift_never_changes_answer(tmp_path, salt):
    assert answer(build(tmp_path, born="1984-02-29", started="2002-02-28", tested="2002-03-01", salt=salt)) == 1

def test_missing_file_and_column_are_reported(tmp_path):
    (tmp_path / "patients.csv").write_text("Id\n")
    with pytest.raises(InputError) as error:
        clean(duckdb.connect(), tmp_path)
    assert "missing file: conditions.csv" in str(error.value)
    assert "BIRTHDATE" in str(error.value)

def test_extra_columns_spaces_and_empty_files(tmp_path):
    for name, header in HEADERS.items():
        (tmp_path / f"{name}.csv").write_text(header + ",EXTRA\n")
    (tmp_path / "patients.csv").write_text(HEADERS["patients"] + ",EXTRA\n a ,1960-01-01,,1,2,3,F,L,R,T,1,M,x\n")
    con = duckdb.connect()
    clean(con, tmp_path)
    assert con.execute("SELECT Id FROM ok_patients").fetchone()[0] == "a"
    assert ("observations", "rejected", "wrong_unit", 0) in report(con)
