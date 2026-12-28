# Design, limits and AI log

## Design
Raw data is loaded into an in-memory DuckDB. Every removed or changed row is logged in `audit` by row number, never by value. Only de-identified tables are written to disk.

## Results on the provided data
Research answer: **66**, matched by a separate pandas script on the raw files.

| Rule | Rows |
|---|---|
| Exact duplicate observations removed | 1,249 |
| Lab unit labels standardised (values unchanged) | 27,443 |
| Medication STOP before START or invalid: STOP blanked, row kept | 70 |

## Cleaning rules
- Rejected and logged: malformed lines, exact duplicates, blank required fields, invalid or future dates, unknown patient, record before birth, conflicting patient ID, non-numeric value, wrong unit, HbA1c outside 2 to 25.
- Fixed and logged: impossible STOP or death date blanked, HbA1c in mmol/mol converted to %, reviewed unit labels standardised. Drug names are reduced to generic ingredients.
- A blank STOP means ongoing and is kept. Rules not listed in the table above affected 0 rows.

## Decisions
- Dates are used as written, with no timezone conversion.
- Names, address and ID numbers become salted hash tokens. The salt stays local.
- Each patient's dates shift back 1 to 365 days. The 18th birthday is computed on real dates, then shifted, so leap years cannot change the answer.
- Globulin (10834-0) was labelled g/L, but its values match g/dL, so only the label changed.
- Kidney function (33914-3) `mL/min` is assumed to be per 1.73 m². The two distributions differ, so this is an assumption.

## Privacy guards and my added feature
The API returns counts only and refuses groups under 10. The brief asked only for a written answer on combined queries. I also coded a first guard: a result is refused if its patient set differs from an earlier one, or from everyone, by 1 to 9 patients.

## Limits
- Three or more queries combined can still get past the guard, and it can refuse harmless queries. A production system would add query budgets or differential privacy.
- No login or rate limit.
- Shifted birth dates are kept and ages over 89 are not grouped.
- Non-numeric observations are left out of the output.

## Left out, and why
- Differential privacy and query budgets: too much to build and test properly in 24 hours.
- Login and a web UI: the brief scores data correctness, privacy and code, not interface.
- An LLM in the pipeline: cleaning rules should give the same result on every run.

## AI log
- Used AI for: planning, pipeline, API and test code, and these notes.
- The differencing guard was suggested by AI, building on the brief's question about combined queries.
- AI got wrong: proposed multiplying globulin by 10. The value distributions showed only the label was wrong. Rejected.
- AI got wrong: the first pandas check crashed on an impossible date. Fixed.
- AI got wrong: drug name cleaning dropped the second ingredient of combination drugs. Fixed.
