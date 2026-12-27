#!/usr/bin/env python3
"""
Merge every list of guests of this property into one, and raise the alarm for booked nights without a login.
(Same file in the Fortuna and Margarita repositories.)

  python3 scripts/merge_access.py --lists DRIVE.csv GMAIL.csv BOOKINGS.csv [--direct DIRECT.csv] --out MERGED.csv
                                  [--summary SUMMARY.json]

- Same reservation number in several lists = one stay. The widest dates win, so access is never too short.
  Direct stays are matched on their arrival day. Their password comes from the lists made on the Mac; the one in the
  Drive file (first list) is used only when no other list has the stay.
- Access always opens 30 days before arrival and closes 1 day after departure.
- "cancelled" in any list closes the stay.
- Login: the one given in a list, else the family name; compound names also work with the last word only.
- WARN lines: 3 or more booked nights in the next 30 days (availability.json) that no known stay covers;
  stays without a reservation number; a reservation number used for two different stays.
"""
import argparse, csv, datetime as dt, json, re, sys
from pathlib import Path
from zoneinfo import ZoneInfo
sys.dont_write_bytecode = True
from build_guide import norm_name, norm_resno

HEAD = "login,password,access_from,access_until,arrival,departure,guest,platform,bookings_row,status".split(",")
DAY = dt.timedelta(days=1)
FAMILY = {"family", "famille", "familie"}


def read(p):
    with open(p, newline="", encoding="utf-8-sig") as f:
        return [{(k or "").strip().lower(): (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(f)]


def date(s):
    try:
        return dt.date.fromisoformat(s)
    except ValueError:
        return None


def logins(name):
    words = [w for w in re.sub(r"\(.*?\)", "", name).split() if w != "?"]
    if any(w.lower() in FAMILY for w in words):        # "Smith family" -> smith
        words = [""] + [w for w in words if w.lower() not in FAMILY]
    out = {" ".join(words[1:]) or name, words[-1]} if words else set()
    for w in list(out):
        out.add(w.lower().translate(str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})))
    return {norm_name(w): w.lower() for w in out if norm_name(w)}


ap = argparse.ArgumentParser()
ap.add_argument("--lists", nargs="+", required=True)
ap.add_argument("--direct")
ap.add_argument("--out", required=True)
ap.add_argument("--availability", default=str(Path(__file__).resolve().parent.parent / "availability.json"))
ap.add_argument("--summary")
ap.add_argument("--today")
a = ap.parse_args()
today = date(a.today) if a.today else dt.datetime.now(ZoneInfo("Europe/Zurich")).date()

stays, fixed, taken, nocode, warn = {}, [], [], [], []
for path in a.lists + ([a.direct] if a.direct else []):
    for r in read(path):
        arr, dep, code = date(r.get("arrival", "")), date(r.get("departure", "")), norm_resno(r.get("password", ""))
        if not (arr and dep):
            if r.get("login") and code:
                fixed.append(r)                       # permanent test login
            continue
        if r.get("platform") == "Family":
            taken.append((arr, dep)); continue
        if not code:
            nocode.append(r); continue
        key = code
        if r.get("platform") == "Direct":
            key = f"direct|{arr}"                  # one direct stay per arrival day
        s = stays.get(key)
        if s and (arr >= s["dep"] or dep <= s["arr"]) and not s["names"].keys() & logins(r["guest"]).keys():
            nocode.append(dict(r, wrong=s["guest"])); continue
        if not s:
            s = stays[key] = dict(names={}, arr=arr, dep=dep, guest=r["guest"], platform=r["platform"], cancelled=False,
                                  old=[], codes=[], src=[])
        pw = s["old" if path == a.lists[0] else "codes"]
        if code not in map(norm_resno, pw):
            pw.append(r["password"])
        s["arr"], s["dep"] = min(s["arr"], arr), max(s["dep"], dep)
        s["cancelled"] |= "cancel" in r.get("status", "").lower()
        s["src"] += [Path(path).stem] if Path(path).stem not in s["src"] else []
        s["names"].update(logins(r["guest"]) if r.get("guest") else {})
        if r.get("login"):
            s["names"][norm_name(r["login"])] = r["login"]

for s in stays.values():
    s["codes"] = s["codes"] or s["old"]
booked = [(date(b["start"]), date(b["end"])) for b in json.loads(Path(a.availability).read_text())["booked"]]
with open(a.out, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f, lineterminator="\n"); w.writerow(HEAD)
    for r in fixed:
        w.writerow([r.get(h, "") for h in HEAD])
    for s in sorted(stays.values(), key=lambda s: s["arr"]):
        for login, code in [(l, c) for c in s["codes"] for l in s["names"].values()]:
            w.writerow([login, code, s["arr"] - 30 * DAY, s["dep"] + DAY, s["arr"], s["dep"], s["guest"], s["platform"],
                        "", "cancelled" if s["cancelled"] else "scheduled"])
        if s["dep"] >= today:
            print(f"{'CANCELLED' if s['cancelled'] else 'ok':<10}{s['arr']} -> {s['dep']}  {s['guest']} "
                  f"({s['platform']}; in {', '.join(s['src'])})")

live = [s for s in stays.values() if not s["cancelled"]]
for r in nocode:
    if date(r["departure"]) < today or "cancel" in r.get("status", "").lower():
        continue
    known = any(s["arr"] == date(r["arrival"]) or logins(s["guest"]).keys() & logins(r["guest"]).keys() for s in live)
    if r.get("wrong"):
        warn.append(dict(kind="number", urgent=not known, text=f"{r['guest']} ({r['arrival']} -> {r['departure']}), BOOKINGS row "
                         f"{r['bookings_row']}: has the reservation number of {r['wrong']}"))
    elif not known:
        warn.append(dict(kind="missing", urgent=date(r["arrival"]) <= today + 30 * DAY, text=f"no reservation number for "
                         f"{r['guest']} ({r['platform']}) {r['arrival']} -> {r['departure']}, BOOKINGS row {r['bookings_row']}"))
taken += [(s["arr"], s["dep"]) for s in live]
gap = [d for d in (today + i * DAY for i in range(31))
       if any(x <= d < y for x, y in booked) and not any(x <= d < y for x, y in taken)]
while gap:
    n = 1
    while n < len(gap) and gap[n] == gap[0] + n * DAY:
        n += 1
    if n >= 3:                                        # shorter gaps are preparation days blocked by the platforms
        warn.append(dict(kind="gap", urgent=True, text=f"booked but no login: {gap[0]} -> {gap[n-1] + DAY}"))
    gap = gap[n:]
for w in warn:
    print("WARN" if w["urgent"] else "NOTE", w["text"])
if a.summary:
    Path(a.summary).write_text(json.dumps(dict(today=str(today), warnings=warn, stays=[
        dict(guest=s["guest"], platform=s["platform"], arrival=str(s["arr"]), departure=str(s["dep"]), opens=str(s["arr"] - 30 * DAY),
             closes=str(s["dep"] + DAY), logins=[l for l in s["names"].values()], passwords=s["codes"], src=s["src"],
             cancelled=s["cancelled"]) for s in sorted(stays.values(), key=lambda s: s["arr"]) if s["dep"] + DAY >= today]),
        indent=1, ensure_ascii=False))
