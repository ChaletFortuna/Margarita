#!/usr/bin/env python3
"""
Prepare the new "FORTUNA GUEST ACCESS.csv" for Google Drive from the merged list, so the Drive file always holds
every known guest (Drive + Gmail + BOOKINGS + direct contracts).

  python3 scripts/drive_access.py --old guide-src/access.csv --new guide-src/merged.csv --out guide-src/drive-upload.csv

- Stays whose access closed more than 60 days ago are dropped; the test login (no dates) is always kept.
- Safety: every stay of the current Drive file that is still recent must be in the new list (same password;
  direct stays: same arrival day, since their password may change),
  otherwise nothing is written and it prints MISSING (exit 2).
- Last line: CHANGED (upload drive-upload.csv) or SAME (leave Drive alone).
"""
import argparse, csv, datetime as dt, sys
from zoneinfo import ZoneInfo

HEAD = "login,password,access_from,access_until,arrival,departure,guest,platform,bookings_row,status".split(",")
KEEP_DAYS = 60

ap = argparse.ArgumentParser()
ap.add_argument("--old", required=True)
ap.add_argument("--new", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--today")
a = ap.parse_args()
today = dt.date.fromisoformat(a.today) if a.today else dt.datetime.now(ZoneInfo("Europe/Zurich")).date()
limit = today - dt.timedelta(days=KEEP_DAYS)


def read(p):
    with open(p, newline="", encoding="utf-8-sig") as f:
        return [{h: (r.get(h) or "").strip() for h in HEAD} for r in csv.DictReader(f)]


def recent(r):
    try:
        return dt.date.fromisoformat(r["access_until"]) >= limit
    except ValueError:
        return not r["arrival"]          # test login without dates: keep


old, new = read(a.old), read(a.new)
keep = [r for r in new if recent(r)]
have = {r["password"].upper() for r in keep}
direct = {r["arrival"] for r in keep if r["platform"] == "Direct"}
lost = [r for r in old if recent(r) and r["password"] and r["password"].upper() not in have
        and not (r["platform"] == "Direct" and r["arrival"] in direct)
        and "cancel" not in r["status"].lower()]
if lost:
    for r in lost:
        print(f"MISSING {r['guest'] or r['login']} {r['arrival']} -> {r['departure']} ({r['platform']})")
    sys.exit(2)

with open(a.out, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f, lineterminator="\n")
    w.writerow(HEAD)
    for r in keep:
        w.writerow([r[h] for h in HEAD])

key = lambda rows: sorted(tuple(r[h] for h in HEAD if h != "bookings_row") for r in rows)
print(f"{len(keep)} rows, {len(old)} before")
print("SAME" if key(keep) == key(old) else "CHANGED")
