#!/usr/bin/env python3
"""The planner's questions: what a BOQ cannot tell a schedule. Suggested answers come from the typed BOQ and a first draft.

Usage: py scripts/questions.py outputs/<job> [--start 2026-01-05]

Reads <job>/lines.csv (from apply_types.py). Runs one uncalibrated draft into <job>/_first_draft/ to see what it would do.
Writes <job>/questions.md (questions, suggested answers, why each matters) and <job>/answers.json (fill in, then build.py).
Never overwrites an answers.json that already exists (the planner may have edited it): writes answers.suggested.json instead.
"""
import argparse
import csv
import datetime as dt
import json
import os
import re
import subprocess
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from worktypes import INFO  # noqa: E402

FLOORISH = re.compile(r"^(ug|b\d|basement|lg|gf|ground|ff|sf|tf|l\d+|level|floor|\d+(st|nd|rd|th)|roof|mezz|podium|pav)", re.I)
BLOCKISH = re.compile(r"(block|bldg|building|villa|tower|wing|unit|house|zone|phase|bloco|casa|torre)\s*\w*$", re.I)
SITEISH = re.compile(r"^(site|external|ext|obra|canteiro|exterior|area externa)", re.I)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job")
    ap.add_argument("--start", default="")
    a = ap.parse_args()
    L = list(csv.DictReader(open(os.path.join(a.job, "lines.csv"), encoding="utf-8-sig")))
    tot = sum(float(r["amount"] or 0) for r in L)

    # locations, in the order they first appear; which one is the site
    locs, money, phase_m = [], defaultdict(float), defaultdict(lambda: defaultdict(float))
    for r in L:
        ws = [w for w in (r["locations"] or "").split("|") if w] or ["(all)"]
        for w in ws:
            if w not in locs:
                locs.append(w)
            money[w] += float(r["amount"] or 0) / len(ws)
            phase_m[w][INFO[r["type"]]["phase"]] += float(r["amount"] or 0) / len(ws)
    locs = [w for w in locs if w != "(all)"] or ["Building"]
    site = next((w for w in locs if SITEISH.match(w)), "")
    if not site:  # a location whose money is mostly preliminaries / running / external
        for w in locs:
            m = phase_m[w]
            if sum(m[p] for p in ("preliminaries", "running", "external")) > 0.6 * sum(m.values()):
                site = w
    rest = [w for w in locs if w != site]
    layout = "blocks" if len(rest) > 1 and sum(bool(BLOCKISH.search(w)) for w in rest) > len(rest) / 2 else "floors"
    order = ([site] if site else []) + rest

    # one uncalibrated draft, to ask about what it would actually do
    d0 = os.path.join(a.job, "_first_draft")
    cmd = [sys.executable, os.path.join(HERE, "plan.py"), os.path.join(a.job, "lines.csv"), "--locations", "|".join(order),
           "--start", a.start or "2026-01-05", "--out", d0, "--layout", layout] + (["--site", site] if site else [])
    subprocess.run(cmd, check=True, capture_output=True)
    D = json.load(open(os.path.join(d0, "schedule.json"), encoding="utf-8"))
    acts = [x for x in D["activities"] if x["phase"] != "running"]
    by_type = defaultdict(lambda: {"amount": 0.0, "days": [], "why": ""})
    for x in acts:
        t = by_type[x["type"]]
        t["amount"] += x["amount"]
        t["days"].append(x["days"])
        t["why"] = t["why"] or x["why"]
    # anchors: the biggest-money type in each of three groups, so the calibration covers structure, envelope/finishes and services
    groups = [("structure", ("substructure", "superstructure")), ("envelope / finishes", ("envelope", "finishes")), ("services", ("services",))]
    anchors = []
    for g, ph in groups:
        c = sorted((k for k in by_type if INFO[k]["phase"] in ph), key=lambda k: -by_type[k]["amount"])
        if c:
            anchors.append((g, c[0]))
    site_ext = sorted({x["type"] for x in acts if x["loc"] == site and x["phase"] in ("external", "services")}) if site else []
    flags = [r for r in L if "planner" in (r.get("reason") or "").lower()]
    flagged = defaultdict(lambda: [0, 0.0])
    for r in flags:
        flagged[r["reason"]][0] += 1
        flagged[r["reason"]][1] += float(r["amount"] or 0)
    weeks = D["week"]
    months = round((dt.date.fromisoformat(D["finish"]) - dt.date.fromisoformat(D["start"])).days / 30.4, 1)

    ans = {"project": os.path.basename(os.path.normpath(a.job)).replace("read-", "").title() + " draft",
           "start": a.start or "", "week": 6 if weeks == 6 else weeks, "currency": ["", ""],
           "locations": order, "site": site, "layout": layout, "waves": "",
           "target_months": None, "anchors": {k: None for _, k in anchors}, "site_early": [], "zones": "1"}
    q = [f"# Planner questions: {ans['project']}", "",
         f"The BOQ gives the work, the money and where it sits ({len(L)} lines, {tot:,.2f}). It does not give the time. "
         "These answers do. Leave one blank and the draft keeps its default, marked as unconfirmed.", "",
         f"First draft with no answers: {len(acts)} activities, {D['start']} to {D['finish']} (about {months} months, {weeks}-day week).", "",
         "## 1. Start date, working week, currency", "",
         f"- Start date? (suggested: {ans['start'] or 'not given - the draft used 2026-01-05'})",
         f"- Working days per week: 5, 6 or 7? (the draft used {weeks})",
         "- BOQ currency code and symbol, e.g. SAR / S.R, BRL / R$ (P6 shows it on every cost)", "",
         "## 2. Locations and how they run", "",
         f"- The lines sit in: {', '.join(order)}. Right names, right order (lowest floor first)?",
         (f"- Site / outside the building: **{site}**. Set-up runs first there, external works after the structure. Right?" if site else
          "- No site / external location found: all lines sit in the building. Add one (e.g. `Site`) if the BOQ has site set-up or external works."),
         f"- Layout: **{layout}**. floors = the structure climbs floor by floor and finishes follow it up; "
         "blocks = separate buildings or zones whose crews move from one to the next.",
         "- Which locations run side by side? e.g. `A,B|C` = A and B together, then C. (blank = one after another)",
         "- Split a large floor into work zones? (number, or `auto`; default 1)", "",
         "## 3. Overall length", "",
         f"- Contract period in months? The first draft runs about {months} months.",
         "  Why it matters: in a test on 17 real schedules, the draft's own length was within 0.75-1.33x of the real job for only 4-6 of 17;"
         " with the planner's length it was 17 of 17.", "",
         "## 4. Three durations you know", ""]
    for g, k in anchors:
        t = by_type[k]
        q.append(f"- **{k.replace('_', ' ')}** ({g}, {t['amount']:,.0f} = {t['amount'] / tot:.0%} of the money): draft "
                 f"{', '.join(map(str, t['days']))} working days per location. How long does one location take on your jobs?")
    q += ["  Why it matters: durations from real schedules are off by about 2.25x on a typical line; three planner durations bring that to about 1.76x"
          " and the rest of the draft scales with them.", ""]
    if site_ext:
        q += ["## 5. Site works: early or after the building's structure?", ""]
        for k in site_ext:
            m = sum(x["amount"] for x in acts if x["type"] == k and x["loc"] == site)
            q.append(f"- **{k.replace('_', ' ')}** on {site} ({m:,.0f}): after set-up (early), or after the structure (default)?")
        q += ["  e.g. a boundary wall is often built early for security; paving and landscaping usually go last.", ""]
    if flagged:
        q += ["## 6. Typing points to confirm", ""]
        q += [f"- {why} ({n} lines, {m:,.0f})" for why, (n, m) in sorted(flagged.items(), key=lambda x: -x[1][1])]
        q += [""]
    q += ["## What this draft is and is not", "",
          "A first-draft programme: activities by trade and location, logic from real schedules, the BOQ money loaded on every activity, "
          "opening in Primavera P6. The planner owns the dates: in testing, the draft's month-by-month cash curve was no better than a plain S-curve, "
          "so do not use it as a cash-flow forecast until the planner has set the durations and sequence."]
    open(os.path.join(a.job, "questions.md"), "w", encoding="utf-8").write("\n".join(q) + "\n")
    p = os.path.join(a.job, "answers.json")
    if os.path.exists(p):
        p = os.path.join(a.job, "answers.suggested.json")
    json.dump(ans, open(p, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(os.path.join(a.job, "questions.md"))
    print(p)


if __name__ == "__main__":
    main()
