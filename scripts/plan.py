#!/usr/bin/env python3
"""BOQ lines -> a draft, cost-loaded schedule: activities by work type and location, durations, logic, dates.

Usage: py scripts/plan.py lines.csv --locations "UG|GF|FF|SF" --start 2025-01-01 --out outputs/job
       [--anchors anchors.csv] [--week 5|6|7] [--rates data/rates.json] [--project "Job"]

lines.csv: line, desc, qty, unit, amount, type, locations
  type       one work type from worktypes.py (Claude picks it from the wording; blank = classify by keywords)
  locations  pipe list of where the line is built, e.g. "GF|FF|SF"; blank = every location. Quantity and money split evenly.
anchors.csv (optional): type, days  -- durations the planner knows. They replace that type's duration and calibrate the rest.

Every duration and link carries its source, so the planner can see what came from real schedules and what is a default.
Writes schedule.json, schedule.csv, report.md.
"""
import argparse
import csv
import datetime as dt
import json
import math
import os
import statistics as st
from collections import defaultdict

from worktypes import INFO, classify, unit_of

HERE = os.path.dirname(os.path.abspath(__file__))
STRUCTURE = ("substructure", "superstructure")


def workdays(start, n, week):
    """Finish date after n working days from start (start counts as day 1)."""
    d, left = start, max(1, n)
    while True:
        if d.weekday() < week:
            left -= 1
            if left == 0:
                return d
        d += dt.timedelta(1)


def next_work(d, week):
    d += dt.timedelta(1)
    while d.weekday() >= week:
        d += dt.timedelta(1)
    return d


def add_work(d, n, week):
    for _ in range(int(n)):
        d = next_work(d, week)
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("lines")
    ap.add_argument("--locations", required=True)
    ap.add_argument("--start", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--anchors")
    ap.add_argument("--week", type=int, default=6, help="working days per week starting Monday (6 = Mon-Sat)")
    ap.add_argument("--rates", default=os.path.join(HERE, "..", "data", "rates.json"))
    ap.add_argument("--project", default="Draft schedule")
    ap.add_argument("--site", default="", help="location that is outside the building (not a floor): set-up first, external works after the structure")
    ap.add_argument("--layout", default="floors", choices=["floors", "blocks"],
                    help="floors: locations stack, structure climbs floor by floor; blocks: separate buildings/zones that can run side by side")
    ap.add_argument("--waves", default="", help="planner's answer: locations that run side by side, comma; waves that follow each other, pipe. e.g. 'A,B|C|D,E'")
    ap.add_argument("--target-days", type=int, default=0, help="planner's answer: overall working days; durations and lags scale to meet it")
    ap.add_argument("--site-early", default="", help="planner's answer: site work types that start after set-up, not after the structure (e.g. fence,drainage_pipe)")
    ap.add_argument("--zones", default="1", help="split each location into N work zones, or 'auto': as many as real activity sizes suggest")
    a = ap.parse_args()
    R = json.load(open(a.rates, encoding="utf-8"))
    locs = [x.strip() for x in a.locations.split("|") if x.strip()]
    os.makedirs(a.out, exist_ok=True)

    # 1 activities: one per work type per location
    acts, unknown = {}, []
    for r in csv.DictReader(open(a.lines, encoding="utf-8-sig")):
        k = (r.get("type") or "").strip() or classify(r.get("desc", ""))
        if k not in INFO:
            unknown.append(r)
            continue
        where = [x.strip() for x in (r.get("locations") or "").split("|") if x.strip()] or locs
        bad = [w for w in where if w not in locs]
        if bad:
            raise SystemExit(f"stopped: line {r['line']} names locations not in --locations: {bad}")
        q, m = float(r.get("qty") or 0), float(r.get("amount") or 0)
        for w in where:
            x = acts.setdefault((k, w), {"type": k, "loc": w, "qty": defaultdict(float), "amount": 0.0, "lines": []})
            x["qty"][unit_of(r.get("unit"))] += q / len(where)
            x["amount"] += m / len(where)
            x["lines"].append(r["line"])

    # 1b zones: real schedules keep activities near a typical size, so a big location is split and crews flow zone to zone
    loe = {n: acts.pop(n) for n in [n for n in acts if INFO[n[0]]["phase"] == "running"]}
    zones = {}
    for w in locs:
        if a.zones == "auto":
            need = []
            for (k, ww), x in acts.items():
                f = R["fits"].get(k, {})
                u = next((u for u in sorted(x["qty"], key=lambda u: -x["qty"][u]) if u in f and x["qty"][u] > 0), None)
                if ww == w and u and INFO[k]["phase"] in STRUCTURE + ("envelope", "finishes"):
                    need.append(x["qty"][u] / f[u]["size"])
            zones[w] = max(1, min(8, round(st.median(need)))) if need else 1
        else:
            zones[w] = int(a.zones)
    if any(v > 1 for v in zones.values()):
        split = {}
        for (k, w), x in acts.items():
            n = zones[w]
            for z in range(n):
                split[(k, f"{w}-Z{z + 1}" if n > 1 else w)] = {**x, "loc": f"{w}-Z{z + 1}" if n > 1 else w,
                                                               "qty": {u: v / n for u, v in x["qty"].items()}, "amount": x["amount"] / n}
        acts = split
        locs = [f"{w}-Z{z + 1}" if zones[w] > 1 else w for w in locs for z in range(zones[w])]

    # 2 durations: fit from real schedules, else the type's median duration, then calibrated by the planner's anchors
    def draft(x):
        g = R.get("group_fits", {}).get(x["type"], {})
        for u, q in sorted(x["qty"].items(), key=lambda z: -z[1]):
            if u in g and q > 0:
                f = g[u]
                return f["a"] * q ** f["b"], f"{q:,.1f} {u}: one trade on one floor/zone, fit from {f['n']} real groups in {f['files']} schedules"
        if x["type"] in R.get("group_days", {}):
            gd = R["group_days"][x["type"]]
            return gd["median"] * a.week / 7, f"median span of {gd['n']} real '{x['type']}' groups on one floor/zone"
        fits = R["fits"].get(x["type"], {})
        for u, q in sorted(x["qty"].items(), key=lambda z: -z[1]):
            if u in fits and q > 0:
                f = fits[u]
                return f["a"] * q ** f["b"], f"{q:,.1f} {u}: fit from {f['n']} real activities in {f['files']} schedules"
        d = R["durations"].get(x["type"])
        if d:
            return d["median"], f"median of {d['n']} real '{x['type']}' activities (no quantity rate)"
        return 5.0, "default 5 days: no real evidence for this type"

    for x in acts.values():
        x["draft"], x["why"] = draft(x)
    anchors = {}
    if a.anchors:
        for r in csv.DictReader(open(a.anchors, encoding="utf-8-sig")):
            anchors[r["type"].strip()] = float(r["days"])
    ratio = [math.log(anchors[x["type"]] / x["draft"]) for x in acts.values() if x["type"] in anchors]
    scale = math.exp(st.median(ratio)) if ratio else 1.0
    for x in acts.values():
        if x["type"] in anchors:
            x["days"], x["why"] = anchors[x["type"]], "planner's duration"
        else:
            x["days"] = x["draft"] * scale
            if ratio:
                x["why"] += f"; scaled x{scale:.2f} to the planner's durations"
        x["days"] = max(1, round(x["days"]))

    # 3 logic
    present = {k for k, _ in acts}
    rules = {(s["pred"], s["succ"]): s for s in R["sequence"] if s["pred"] in present and s["succ"] in present}
    links = {}
    out_of = defaultdict(set)

    def loops(p, s):  # would p -> s close a loop?
        seen, todo = set(), [s]
        while todo:
            n = todo.pop()
            if n == p:
                return True
            if n not in seen:
                seen.add(n)
                todo += list(out_of[n])
        return False

    skipped = []

    def link(p, s, why, typ="FS", lag=0):
        if p in acts and s in acts and p != s and (p, s) not in links:
            if loops(p, s):
                skipped.append((p, s, why))
                return
            if isinstance(lag, tuple):
                lag = max(0, round(lag[1] * acts[p]["days"]))
            links[(p, s)] = {"type": typ, "lag": lag, "why": why}
            out_of[p].add(s)

    wave_of = {}
    for i, grp in enumerate(x for x in a.waves.split("|") if x.strip()):
        for w in grp.split(","):
            if w.strip():
                wave_of[w.strip()] = i
    site = a.site.strip()
    floors = [w for w in locs if w != site and not w.startswith(site + "-Z")] if site else locs
    for li, w in enumerate(locs):
        if site and w not in floors:
            continue
        here = sorted((k for k, ww in acts if ww == w), key=lambda k: INFO[k]["order"])
        for (pk, sk), s in sorted(rules.items(), key=lambda z: -z[1]["n"]):  # strongest evidence first
            if pk in here and sk in here and INFO[pk]["order"] < INFO[sk]["order"]:  # learnt links must agree with the order of work
                ov = R.get("overlap", {}).get(f"{pk}>{sk}")
                why = f"real schedules: {s['n']} links {pk}->{sk}, {s['against']} the other way"
                if ov is not None and ov < 1:
                    link((pk, w), (sk, w), why + f"; starts {ov:.0%} into it", "SS", ("ov", ov))
                else:
                    link((pk, w), (sk, w), why, "FS", 0)
        struct = [k for k in here if INFO[k]["phase"] in STRUCTURE]
        for i, k in enumerate(here[1:], 1):  # nothing left without a predecessor in its location
            if not any(sk == (k, w) for _, sk in links):
                if struct and INFO[k]["phase"] not in STRUCTURE and k not in struct:
                    link((struct[-1], w), (k, w), "follows this floor's structure")
                else:
                    link((here[i - 1], w), (k, w), "default order of work (no learnt link)")
        if struct and here[0] not in struct and not any(sk == (here[0], w) for _, sk in links):
            link((struct[-1], w), (here[0], w), "follows this floor's structure")
        for k in here:  # a learnt link (e.g. drainage -> screed) never lets a finish start before the structure it sits on
            if struct and INFO[k]["phase"] == "finishes":
                link((struct[-1], w), (k, w), "follows this floor's structure")
        fi = floors.index(w)
        if wave_of:
            wv = wave_of.get(w.split("-Z")[0], 0)
            mates = [x for x in floors[:fi] if wave_of.get(x.split("-Z")[0], 0) == wv]
            if mates:  # side by side with the location before it in the same wave: crews move on
                prev = mates[-1]
                for k in here:
                    if (k, prev) in acts:
                        cs = R.get("crew_step", {}).get(k)
                        link((k, prev), (k, w), f"same wave; crew moves on {cs or 0:.0%} in (real schedules)", "SS", ("ov", cs or 0))
            elif wv:  # first location of a later wave: after the previous wave's structure
                pw = [x for x in floors if wave_of.get(x.split("-Z")[0], 0) == wv - 1]
                below = [n for n in acts if n[1] in pw and INFO[n[0]]["phase"] in STRUCTURE]
                if below and here:
                    link(max(below, key=lambda n: INFO[n[0]]["order"]), (here[0], w), "planner: this wave follows the previous wave's structure")
                elif here:
                    firsts = [n for n in acts if n[1] in pw]
                    if firsts:
                        f0 = min(firsts, key=lambda n: INFO[n[0]]["order"])
                        link(f0, (here[0], w), "planner: this wave follows the previous wave", "SS", ("ov", 1.0))
        elif fi and a.layout == "blocks":  # separate blocks: only the same crews move on from one block to the next
            prev = floors[fi - 1]
            for k in here:
                if (k, prev) in acts:
                    cs = R.get("crew_step", {}).get(k)
                    link((k, prev), (k, w), f"same crew moves on, {cs or 0:.0%} into the previous block (real schedules)", "SS", ("ov", cs or 0))
        elif fi:  # structure climbs: this floor's first structural activity follows the floor below's last
            prev = floors[fi - 1]
            below = [k for k, ww in acts if ww == prev and INFO[k]["phase"] in STRUCTURE]
            mine = [k for k in here if INFO[k]["phase"] in STRUCTURE]
            if below and mine:
                link((max(below, key=lambda k: INFO[k]["order"]), prev), (mine[0], w), "structure goes up floor by floor")
            elif below and here:
                link((max(below, key=lambda k: INFO[k]["order"]), prev), (here[0], w), "work starts after the floor below's structure")
            for k in here:  # the same crew moves up
                if (k, prev) in acts:
                    cs = R.get("crew_step", {}).get(k)
                    if cs is not None and cs < 1:
                        link((k, prev), (k, w), f"same crew moves on, {cs:.0%} into the previous floor/zone (real schedules)", "SS", ("ov", cs))
                    elif INFO[k]["phase"] not in STRUCTURE:
                        link((k, prev), (k, w), "same crew moves up a floor")

    early = {x.strip() for x in a.site_early.split(",") if x.strip()}
    if site:
        sw = [w for w in locs if w not in floors]
        sacts = sorted((n for n in acts if n[1] in sw), key=lambda n: INFO[n[0]]["order"])
        setup = [n for n in sacts if INFO[n[0]]["phase"] == "preliminaries"]
        bstruct = [n for n in acts if n[1] in floors and INFO[n[0]]["phase"] in STRUCTURE]
        first = [n for n in acts if n[1] == floors[0]]
        for n in first:
            for u in setup:
                link(u, n, "site set-up comes first")
        topstruct = max(bstruct, key=lambda n: (floors.index(n[1]), INFO[n[0]]["order"])) if bstruct else None
        for n in sacts:
            if n in setup:
                continue
            if INFO[n[0]]["phase"] == "external" and topstruct and n[0] not in early:
                link(topstruct, n, "external works follow the building's structure")
            if INFO[n[0]]["phase"] == "handover":  # e.g. an inauguration plaque on site: after the building's last work
                for m in [m for m in acts if m[1] in floors and not any(p == m for p, _ in links)]:
                    link(m, n, "handover comes after the building's work")
            for u in setup:
                link(u, n, "site set-up comes first")
        prev = None
        for n in sacts:  # one site crew works through the site in order
            if prev and n not in setup and prev not in setup and INFO[prev[0]]["phase"] == INFO[n[0]]["phase"] and (prev[0] in early) == (n[0] in early):
                link(prev, n, "site works in order")
            prev = n

    # drop links already implied by a longer path (keeps the network readable)
    succ = defaultdict(set)
    for p, s in links:
        succ[p].add(s)

    def reach(p, s, skip):
        seen, st_ = set(), [n for n in succ[p] if n != skip]
        while st_:
            n = st_.pop()
            if n == s:
                return True
            if n not in seen:
                seen.add(n)
                st_ += list(succ[n])
        return False

    for (p, s) in list(links):
        if links[(p, s)]["type"] == "FS" and reach(p, s, s):
            del links[(p, s)]
            succ[p].discard(s)

    # 4 dates (forward and backward pass)
    order = []
    indeg = defaultdict(int)
    for _, s in links:
        indeg[s] += 1
    ready = sorted((k for k in acts if not indeg[k]), key=lambda k: (locs.index(k[1]), INFO[k[0]]["order"]))
    pred = defaultdict(list)
    for (p, s), l in links.items():
        pred[s].append((p, l))
    while ready:
        n = ready.pop(0)
        order.append(n)
        for s in sorted(succ[n]):
            indeg[s] -= 1
            if indeg[s] == 0:
                ready.append(s)
    if len(order) != len(acts):
        raise SystemExit("stopped: the logic has a loop")
    start = dt.date.fromisoformat(a.start)
    while start.weekday() >= a.week:
        start += dt.timedelta(1)
    def cpm():
        es, ef = {}, {}
        for n in order:
            e = 0
            for p, l in pred[n]:
                e = max(e, es[p] + l["lag"] if l["type"] == "SS" else ef[p] + 1)
            es[n], ef[n] = e, e + acts[n]["days"] - 1
        last = max(ef.values())
        lf = {}
        for n in reversed(order):
            v = last
            for s_ in succ[n]:
                l = links[(n, s_)]
                ls = lf[s_] - acts[s_]["days"] + 1
                v = min(v, ls - l["lag"] + acts[n]["days"] - 1 if l["type"] == "SS" else ls - 1)
            lf[n] = v
        return es, ef, lf, last

    es, ef, lf, last = cpm()
    fit = 1.0
    if a.target_days:  # planner's overall length: scale durations and lags (planner's own durations stay)
        base = {n: acts[n]["days"] for n in acts}
        lag0 = {k: l["lag"] for k, l in links.items()}
        for _ in range(12):
            fit *= a.target_days / (last + 1)
            for n in acts:
                if acts[n]["why"] != "planner's duration":
                    acts[n]["days"] = max(1, round(base[n] * fit))
            for k, l in links.items():
                l["lag"] = max(0, round(lag0[k] * fit))
            es, ef, lf, last = cpm()
            if abs(last + 1 - a.target_days) <= max(2, a.target_days * .02):
                break
        for n in acts:
            if acts[n]["why"] != "planner's duration":
                acts[n]["why"] += f"; scaled x{fit:.2f} to the planner's overall length"
    cal = [start]
    while len(cal) <= last:
        cal.append(next_work(cal[-1], a.week))
    ES = {n: cal[es[n]] for n in acts}
    EF = {n: cal[ef[n]] for n in acts}
    end = cal[last]
    idx = {d: i for i, d in enumerate(cal)}
    for n in acts:
        acts[n]["float"] = lf[n] - ef[n]

    for n, x in loe.items():  # running costs: spread over the whole job
        x.update(days=last + 1, float=0, why="running cost: spread over the whole job")
        acts[n] = x
        ES[n], EF[n] = start, end

    # 5 write
    ids = {n: f"{INFO[n[0]]['order']:03d}-{n[1]}" for n in acts}
    name = lambda n: f"{n[0].replace('_', ' ').capitalize()} - {n[1]}"  # noqa: E731
    out = {"project": a.project, "start": str(start), "finish": str(end), "week": a.week, "locations": locs, "scale": round(scale, 3),
           "activities": [{"id": ids[n], "name": name(n), "type": n[0], "loc": n[1], "phase": INFO[n[0]]["phase"], "days": acts[n]["days"],
                           "start": str(ES[n]), "finish": str(EF[n]), "float": acts[n]["float"], "amount": round(acts[n]["amount"], 2),
                           "qty": {u: round(v, 2) for u, v in acts[n]["qty"].items()}, "lines": acts[n]["lines"], "why": acts[n]["why"]}
                          for n in sorted(acts, key=lambda n: (ES[n], INFO[n[0]]["order"]))],
           "links": [{"pred": ids[p], "succ": ids[s], **l} for (p, s), l in links.items()],
           "unplaced": [{"line": r["line"], "desc": r.get("desc", "")[:80], "amount": r.get("amount")} for r in unknown]}
    json.dump(out, open(os.path.join(a.out, "schedule.json"), "w", encoding="utf-8"), indent=1)
    with open(os.path.join(a.out, "schedule.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "name", "days", "start", "finish", "float", "amount", "predecessors", "duration source"])
        pmap = defaultdict(list)
        for l in out["links"]:
            pmap[l["succ"]].append(l["pred"] + ("" if l["type"] == "FS" else f" {l['type']}+{l['lag']}"))
        for x in out["activities"]:
            w.writerow([x["id"], x["name"], x["days"], x["start"], x["finish"], x["float"], x["amount"], "; ".join(pmap[x["id"]]), x["why"]])
    total = sum(x["amount"] for x in acts.values())
    rep = [f"# Draft schedule: {a.project}", "", f"{len(acts)} activities, {len(links)} links, {start} to {end} "
           f"({idx[end] + 1} working days, {a.week}-day week). Money placed: {total:,.2f}.", "",
           "Durations: " + (f"calibrated x{scale:.2f} to {len(ratio)} planner durations." if ratio else
                            "NOT calibrated. Real schedules disagree on durations by about 2x; give 3 durations you know (anchors.csv) and the rest scale."),
           "", "## Ask the planner first", ""]
    big = sorted((x for x in out["activities"] if x["why"] != "planner's duration"), key=lambda x: -x["amount"])[:5]
    rep += [f"- {x['name']}: draft {x['days']} days ({x['why']}). Right?" for x in big]
    if unknown:
        rep += ["", "## Lines not placed", ""] + [f"- {u['line']}: {u.get('desc', '')[:70]} ({u.get('amount')})" for u in unknown]
    open(os.path.join(a.out, "report.md"), "w", encoding="utf-8").write("\n".join(rep) + "\n")
    print("\n".join(rep[:4]))
    print(a.out)


if __name__ == "__main__":
    main()
