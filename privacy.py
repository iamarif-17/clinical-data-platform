"""Write the research dataset: keyed tokens for identifiers, shifted dates."""
from clean import day

def token(salt, prefix, expr):
    return f"'{prefix}-' || left(sha256('{salt}|{prefix}|' || {expr}), 16)"

def generic(col):
    """Drop brand, duration prefix and strength from each ingredient of a drug name."""
    part = "trim(regexp_replace(regexp_replace(x, '^\\d+ hr ', ''), " \
           "'\\s+[\\d.]+\\s*(mg|mcg|ml|unt|meq|actuat|g|%).*$', ''))"
    name = f"regexp_replace(lower({col}), '\\s*\\[.*?\\]', '', 'g')"
    return f"array_to_string(list_transform(string_split({name}, ' / '), lambda x: {part}), ' / ')"

def publish(con, salt, out):
    con.execute(f"ATTACH '{out}' AS safe")
    # One offset per patient (1 to 365 days back), used in all four tables.
    con.execute(f"""CREATE TABLE ids AS SELECT Id,
        {token(salt, 'P', 'Id')} AS pid,
        1 + CAST(hash('{salt}' || Id) % 365 AS INTEGER) AS off FROM ok_patients""")
    birth = day("BIRTHDATE")
    # adult_date is computed on REAL dates then shifted, so leap years cannot change the answer.
    con.execute(f"""CREATE TABLE safe.patients AS SELECT pid,
        {token(salt, 'N', "concat_ws(' ', FIRST, LAST)")} AS name_id,
        {token(salt, 'A', "concat_ws(' ', ADDRESS, CITY, ZIP)")} AS address_id,
        {token(salt, 'S', 'SSN')} AS ssn_id,
        {token(salt, 'D', 'DRIVERS')} AS drivers_id,
        {token(salt, 'X', 'PASSPORT')} AS passport_id,
        ({birth}) - off AS birth_date,
        CAST(({birth}) + INTERVAL 18 YEAR AS DATE) - off AS adult_date,
        ({day('DEATHDATE')}) - off AS death_date, GENDER AS gender
        FROM ok_patients JOIN ids USING (Id)""")
    for table in ["conditions", "medications"]:
        extra = f", {generic('DESCRIPTION')} AS generic_name" if table == "medications" else ", DESCRIPTION AS description"
        con.execute(f"""CREATE TABLE safe.{table} AS SELECT pid,
            ({day('START')}) - off AS start_date, ({day('STOP')}) - off AS stop_date,
            CODE AS code {extra} FROM ok_{table} t JOIN ids ON t.PATIENT = ids.Id""")
    # Free-text results are left out: they can carry identifying detail.
    con.execute(f"""CREATE TABLE safe.observations AS SELECT pid, ({day('DATE')}) - off AS obs_date,
        CODE AS code, DESCRIPTION AS description, TRY_CAST(VALUE AS DOUBLE) AS value, UNITS AS unit
        FROM ok_observations t JOIN ids ON t.PATIENT = ids.Id WHERE TYPE = 'numeric'""")
    con.execute("CREATE TABLE safe.audit AS SELECT * FROM audit")
