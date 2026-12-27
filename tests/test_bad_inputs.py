"""Bad inputs on made-up data."""
import duckdb, pytest
from fastapi.testclient import TestClient
from api import create_app
from clean import clean
from privacy import publish

@pytest.fixture
def db(tmp_path):
    pt = "Id,BIRTHDATE,DEATHDATE,SSN,DRIVERS,PASSPORT,FIRST,LAST,ADDRESS,CITY,ZIP,GENDER\n"
    c = "START,STOP,PATIENT,CODE,DESCRIPTION\n"
    m = "START,STOP,PATIENT,CODE,DESCRIPTION\n"
    o = "DATE,PATIENT,CODE,DESCRIPTION,VALUE,UNITS,TYPE\n"
    for i in range(30):
        pt += f"id{i},1960-01-01,,999-{i},S{i},X{i},Zed{i},Qux{i},{i} Road,Town,01700,M\n"
        o += f"2002-01-01,id{i},4548-4,HbA1c,6.5,%,numeric\n"
        if i < 20: c += f"2000-01-01,,id{i},44054006,Diabetes\n"
        if i < 21: c += f"2000-01-01,,id{i},111,Other\n"
        if i < 3: c += f"2000-01-01,,id{i},222,Rare\n"
    o += "2003-01-01,id0,4548-4,HbA1c,6,g/L,numeric\n"       # wrong unit
    o += "2003-02-30,id0,4548-4,HbA1c,6,%,numeric\n"         # impossible date
    o += "2003-01-01,ghost,4548-4,HbA1c,6,%,numeric\n"       # unknown patient
    for name, text in zip(["patients", "conditions", "medications", "observations"], [pt, c, m, o]):
        (tmp_path / f"{name}.csv").write_text(text)
    con = duckdb.connect()
    clean(con, tmp_path)
    publish(con, "test-salt", str(tmp_path / "clean.duckdb"))
    con.close()
    return tmp_path

@pytest.fixture
def client(db):
    return TestClient(create_app(str(db / "clean.duckdb"), str(db / "history.json")))

@pytest.mark.parametrize("reason", ["wrong_unit", "invalid_date", "unknown_patient"])
def test_bad_row_is_rejected_and_logged(db, reason):
    con = duckdb.connect(str(db / "clean.duckdb"))
    assert con.execute("SELECT count(*) FROM audit WHERE reason = ?", [reason]).fetchone()[0] == 1

def test_no_identifiers_in_output(db):
    con = duckdb.connect(str(db / "clean.duckdb"))
    dump = "".join(str(con.execute(f"SELECT * FROM {t}").fetchall())
                   for t in ["patients", "conditions", "medications", "observations", "audit"])
    for secret in ["id1'", "999-1'", "Zed1", "Qux1", "1 Road", "ghost"]:
        assert secret not in dump

def test_small_group_refused(client):
    assert client.get("/count/diagnosis?code=222").status_code == 403

def test_differencing_refused(client):
    assert client.get("/count/diagnosis?code=44054006").json() == {"patients": 20}
    # 21 minus 20 would single out one person
    assert client.get("/count/diagnosis?code=111").status_code == 403

def test_injection_rejected(client):
    assert client.get("/count/diagnosis", params={"code": "1' OR '1'='1"}).status_code == 422
