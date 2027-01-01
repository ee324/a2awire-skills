#!/usr/bin/env python3
"""Look for columns that give away the label, before you publish a dataset. Sends nothing.

  python3 check_leakage.py dataset.json 'Your prompt with {payload.price}'

Python 3.9+, standard library only. dataset.json is the same JSON that you send to
POST /api/v1/datasets/validate. The prompt template is optional.
"""
import collections, json, re, sys

if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
    sys.exit(__doc__)
data = json.load(open(sys.argv[1], encoding="utf-8"))                       # the same JSON that you send to validate
template = sys.argv[2] if len(sys.argv) > 2 else ""       # your prompt template, if you have one
rows, listed, found = data["rows"], data.get("time_bound_fields", []), 0


def warn(text):
    global found
    found += 1
    print("CHECK", text)


for field in sorted({name for row in rows for name in row["payload"]}):
    pairs = [(row["payload"][field], row["label"]) for row in rows
             if row["payload"].get(field) is not None and row.get("label") is not None]
    # Equal in nearly every row, or never equal for a yes or no: both give away the answer.
    same = sum(str(value) == str(label) for value, label in pairs) / max(len(pairs), 1)
    labels = collections.Counter(str(label) for _, label in pairs)
    usual = max(labels.values(), default=0) / max(len(pairs), 1)          # always guessing the usual label
    yes_no = len(labels) == 2 and len({str(value) for value, _ in pairs}) == 2
    match = max(same, 1 - same) if yes_no else same
    if match >= 0.95 and match >= usual + 0.1:
        warn(f"{field}: gives the label in {match:.0%} of {len(pairs)} rows, guessing gives {usual:.0%}")
    timed = sum(field in (row.get("knowable_at") or {}) for row in rows)
    if timed and field not in listed:
        warn(f"{field}: has a time but is not in time_bound_fields, so validate does not check it")
    if field in listed and timed < len(rows):
        warn(f"{field}: no knowable_at in {len(rows) - timed} rows")
if re.search(r"\{label\b", template):
    warn("the prompt template contains the label")
print(found, "things to check. 0 does not prove that the data is clean.")
