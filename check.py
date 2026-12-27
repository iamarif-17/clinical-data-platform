"""Independent pandas cross-check on the RAW files. Usage: python check.py <folder>"""
import sys
import pandas as pd

def read(name):
    return pd.read_csv(f"{sys.argv[1]}/{name}.csv", dtype=str)

p, c, m, o = map(read, ["patients", "conditions", "medications", "observations"])
m = m[m.DESCRIPTION.str.contains("metformin", case=False, na=False)]
first = pd.to_datetime(m.START.str[:10], errors="coerce").groupby(m.PATIENT).min()
birth = pd.to_datetime(p.drop_duplicates("Id").set_index("Id").BIRTHDATE)
adults = {i for i, d in first.items() if i in birth and birth[i] + pd.DateOffset(years=18) <= d}
diabetic = set(c[c.CODE == "44054006"].PATIENT)
a = o[(o.CODE == "4548-4") & (pd.to_numeric(o.VALUE, errors="coerce") > 5.7)]
later = set(a.PATIENT[pd.to_datetime(a.DATE.str[:10], errors="coerce") > a.PATIENT.map(first)])
print("pandas answer:", len(adults & diabetic & later))
