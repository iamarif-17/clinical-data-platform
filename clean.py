"""Load raw CSVs, log every removed or changed row, keep the good ones."""
from pathlib import Path

DATE_COLS = {"patients": "BIRTHDATE", "conditions": "START",
             "medications": "START", "observations": "DATE"}
REQUIRED = {"patients": ["Id", "BIRTHDATE"],
            "conditions": ["START", "PATIENT", "CODE"],
            "medications": ["START", "PATIENT", "CODE", "DESCRIPTION"],
            "observations": ["DATE", "PATIENT", "CODE", "VALUE"]}

def day(col):
    """Calendar date exactly as written (no timezone conversion)."""
    return (f"CASE WHEN regexp_matches({col}, '^\\d{{4}}-\\d{{2}}-\\d{{2}}($|T)') "
            f"THEN TRY_CAST(left({col}, 10) AS DATE) END")

def load(con, folder, table):
    path = str(Path(folder) / f"{table}.csv").replace("'", "''")
    con.execute(f"""CREATE TABLE raw_{table} AS SELECT row_number() OVER () AS rn, *
        FROM read_csv('{path}', header=true, delim=',', quote='"',
                      all_varchar=true, store_rejects=true)""")

def filter_table(con, table, rules):
    """rules: ordered (reason, sql_condition). First match rejects the row."""
    case = " ".join(f"WHEN {cond} THEN '{reason}'" for reason, cond in rules)
    con.execute(f"CREATE TABLE f_{table} AS SELECT *, CASE {case} END AS reason FROM raw_{table}")
    con.execute(f"""INSERT INTO audit SELECT '{table}', rn, 'rejected', reason
                    FROM f_{table} WHERE reason IS NOT NULL""")
    con.execute(f"CREATE TABLE ok_{table} AS SELECT * EXCLUDE (reason) FROM f_{table} WHERE reason IS NULL")

def base_rules(con, table):
    cols = [r[0] for r in con.execute(f"DESCRIBE raw_{table}").fetchall() if r[0] != "rn"]
    every = ", ".join(f'"{c}"' for c in cols)
    con.execute(f"""CREATE TABLE d_{table} AS SELECT rn FROM raw_{table}
        QUALIFY row_number() OVER (PARTITION BY {every} ORDER BY rn) > 1""")
    rules = [("duplicate_row", f"rn IN (SELECT rn FROM d_{table})")]
    rules += [(f"blank_{c.lower()}", f"{c} IS NULL") for c in REQUIRED[table]]
    rules.append(("invalid_date", f"({day(DATE_COLS[table])}) IS NULL"))
    rules.append(("future_date", f"({day(DATE_COLS[table])}) > current_date"))
    return rules

def clean(con, folder):
    con.execute("CREATE TABLE audit(table_name VARCHAR, row_num BIGINT, action VARCHAR, reason VARCHAR)")
    for table in DATE_COLS:
        load(con, folder, table)
    con.execute("""INSERT INTO audit SELECT DISTINCT
        regexp_extract(s.file_path, '([a-z]+)\\.csv$', 1), e.line, 'rejected', 'malformed_line'
        FROM reject_errors e JOIN reject_scans s USING (scan_id, file_id)""")

    rules = base_rules(con, "patients")
    con.execute("""CREATE TABLE d_id AS SELECT rn FROM raw_patients
        QUALIFY row_number() OVER (PARTITION BY Id ORDER BY rn) > 1""")
    filter_table(con, "patients", rules + [("conflicting_patient_id", "rn IN (SELECT rn FROM d_id)")])

    for table in ["conditions", "medications", "observations"]:
        date = day(DATE_COLS[table])
        rules = base_rules(con, table) + [
            ("unknown_patient", "PATIENT NOT IN (SELECT Id FROM ok_patients)"),
            ("before_birth", f"""({date}) < (SELECT {day('BIRTHDATE')} FROM ok_patients p
                                 WHERE p.Id = raw_{table}.PATIENT)""")]
        filter_table(con, table, rules)

    # Impossible STOP: keep the row (START is still valid), blank the STOP, log it.
    for table in ["conditions", "medications"]:
        bad = f"STOP IS NOT NULL AND (({day('STOP')}) IS NULL OR ({day('STOP')}) < ({day('START')}))"
        con.execute(f"INSERT INTO audit SELECT '{table}', rn, 'fixed', 'invalid_stop_blanked' FROM ok_{table} WHERE {bad}")
        con.execute(f"UPDATE ok_{table} SET STOP = NULL WHERE {bad}")
    normalise_labs(con)

def normalise_labs(con):
    """One unit per lab code. HbA1c is always %; others use their most common unit."""
    con.execute("""CREATE TABLE units AS SELECT CODE, mode(UNITS) AS unit FROM ok_observations
                   WHERE TYPE = 'numeric' GROUP BY CODE""")
    con.execute("UPDATE units SET unit = '%' WHERE CODE = '4548-4'")
    ifcc = "CODE = '4548-4' AND UNITS = 'mmol/mol' AND TRY_CAST(VALUE AS DOUBLE) IS NOT NULL"
    con.execute(f"INSERT INTO audit SELECT 'observations', rn, 'fixed', 'hba1c_converted_to_percent' FROM ok_observations WHERE {ifcc}")
    con.execute(f"""UPDATE ok_observations SET UNITS = '%',
        VALUE = CAST(round(CAST(VALUE AS DOUBLE) / 10.929 + 2.15, 2) AS VARCHAR) WHERE {ifcc}""")
    # Reviewed unit variants: labels change, values do not. Any other unit is still rejected.
    con.execute("UPDATE units SET unit = 'g/dL' WHERE CODE = '10834-0'")
    for code, old, new in [
        ("1742-6", "[iU]/L", "U/L"), ("1920-8", "[iU]/L", "U/L"),
        ("6768-6", "[iU]/L", "U/L"), ("10834-0", "g/L", "g/dL"),
        ("33914-3", "mL/min", "mL/min/{1.73_m2}")]:
        cond = f"CODE = '{code}' AND UNITS = '{old}'"
        con.execute(f"INSERT INTO audit SELECT 'observations', rn, 'fixed', 'unit_label_standardised' FROM ok_observations WHERE {cond}")
        con.execute(f"UPDATE ok_observations SET UNITS = '{new}' WHERE {cond}")
    for reason, cond in [
        ("non_numeric_value", "TYPE = 'numeric' AND TRY_CAST(VALUE AS DOUBLE) IS NULL"),
        ("wrong_unit", """TYPE = 'numeric' AND UNITS IS DISTINCT FROM
                          (SELECT unit FROM units u WHERE u.CODE = ok_observations.CODE)"""),
        ("implausible_hba1c", "CODE = '4548-4' AND NOT coalesce(TRY_CAST(VALUE AS DOUBLE) BETWEEN 2 AND 25, false)")]:
        con.execute(f"INSERT INTO audit SELECT 'observations', rn, 'rejected', '{reason}' FROM ok_observations WHERE {cond}")
        con.execute(f"DELETE FROM ok_observations WHERE {cond}")
