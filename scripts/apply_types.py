#!/usr/bin/env python3
"""brief.csv + Claude's decisions.csv -> lines.csv for plan.py, with checks. Stops on anything unresolved.

Usage: py scripts/apply_types.py outputs/<job> --locations "Site|UG|GF|FF"

Reads <job>/brief.csv and <job>/decisions.csv (key,type,locations,reason; see types.md).
Writes <job>/lines.csv and <job>/typing.md (money per type, who decided each line, unit warnings, money check).
"""
import argparse
import csv
import os
import re
import sys
import unicodedata
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from worktypes import INFO, unit_of  # noqa: E402


def fold(s):  # case, accents and spacing never decide a match
    s = unicodedata.normalize("NFKD", s or "")
    return " ".join("".join(c for c in s if not unicodedata.combining(c)).lower().split())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job")
    ap.add_argument("--locations", required=True)
    a = ap.parse_args()
    locs = [x.strip() for x in a.locations.split("|") if x.strip()]
    rd = lambda n: list(csv.DictReader(open(os.path.join(a.job, n), encoding="utf-8-sig")))  # noqa: E731
    brief, dec = rd("brief.csv"), rd("decisions.csv")
    ids = {b["line"] for b in brief}
    by_line, rules, errors = {}, [], []  # rules in file order: a later rule overrides an earlier one
    for d in dec:
        k, t = d["key"].strip(), d["type"].strip()
        if t != "skip" and t not in INFO:
            errors.append(f"{k}: unknown type '{t}'")
        bad = [w for w in (d.get("locations") or "").split("|") if w.strip() and w.strip() not in locs]
        if bad:
            errors.append(f"{k}: locations not in --locations: {bad}")
        if k.lower().startswith("id~="):  # a pattern over line ids, e.g. id~=(^|\s)02\.16\. for one BOQ section
            rx = re.compile(k.split("=", 1)[1])
            if not any(rx.search(b["line"]) for b in brief):
                errors.append(f"{k}: matches no line id")
            rules.append(("id rule", lambda b, rx=rx: bool(rx.search(b["line"])), d))
        elif k.lower().startswith("chapter="):
            words = fold(k.split("=", 1)[1])
            if not any(fold(b["chapter"]).startswith(words) for b in brief):
                errors.append(f"{k}: matches no chapter")
            rules.append(("chapter rule", lambda b, w=words: fold(b["chapter"]).startswith(w), d))
        elif k in ids:
            by_line[k] = d
        else:
            errors.append(f"{k}: no such line in brief.csv")

    out, src, warn, skipped, undecided = [], defaultdict(lambda: [0, 0.0]), [], [], []
    for b in brief:
        d, who = by_line.get(b["line"]), "line rule"
        if d is None:
            who, d = next(((k, d) for k, f, d in reversed(rules) if f(b)), (None, None))
        if d is None:
            who = "keyword guess"
        if d is None:
            if b["status"] != "auto":
                undecided.append(b)
                continue
            d = {"type": b["guess"], "locations": "", "reason": "keyword guess, unit fits"}
        t, amt = d["type"].strip(), float(b["amount"] or 0)
        src[who][0] += 1
        src[who][1] += amt
        if t == "skip":
            skipped.append((b, d["reason"]))
            continue
        out.append({"line": b["line"], "desc": b["desc"], "qty": b["qty"], "unit": b["unit"], "amount": b["amount"], "type": t,
                    "locations": (d.get("locations") or "").strip(), "reason": d.get("reason", ""), "decided_by": who})
    acts = defaultdict(list)  # an activity with no quantity in its type's unit gets a median duration, not a rate
    for r in out:
        acts[(r["type"], r["locations"])].append(r)
    for (t, w), rs in acts.items():
        u = INFO[t]["unit"]
        if u and not any(unit_of(r["unit"]) == u or (u == "t" and unit_of(r["unit"]) == "kg") for r in rs):
            m = sum(float(r["amount"] or 0) for r in rs)
            warn.append(f"{t} @ {w or 'all locations'}: no line in {u} ({', '.join(sorted({r['unit'] for r in rs}))}; {len(rs)} lines, {m:,.0f}): "
                        f"duration = the type's median span, not a quantity rate")
    if undecided:
        chaps = defaultdict(list)
        for b in undecided:
            chaps[b["chapter"]].append(b["line"])
        errors.append(f"{len(undecided)} open lines have no decision:\n" + "\n".join(f"  {c}: {', '.join(v[:8])}{' ...' if len(v) > 8 else ''}"
                                                                                for c, v in list(chaps.items())[:25]))
    if errors:
        raise SystemExit("stopped:\n" + "\n".join(errors))

    tot = sum(float(b["amount"] or 0) for b in brief)
    got = sum(float(r["amount"] or 0) for r in out) + sum(float(b["amount"] or 0) for b, _ in skipped)
    if abs(tot - got) > 0.01:
        raise SystemExit(f"stopped: money check {got:,.2f} vs BOQ {tot:,.2f}")
    with open(os.path.join(a.job, "lines.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, list(out[0]))
        w.writeheader()
        w.writerows(out)
    per = defaultdict(lambda: [0, 0.0])
    for r in out:
        per[r["type"]][0] += 1
        per[r["type"]][1] += float(r["amount"] or 0)
    md = [f"# BOQ typing check: {os.path.basename(os.path.normpath(a.job))}", "",
          f"{len(brief)} BOQ lines, {tot:,.2f}. Typed {len(out)}, skipped {len(skipped)} ({sum(float(b['amount'] or 0) for b, _ in skipped):,.2f}). "
          f"Money check: typed + skipped = BOQ total.", "", "## Who decided", "", "| by | lines | money |", "|---|---|---|"]
    md += [f"| {k} | {n} | {v / tot:.1%} |" for k, (n, v) in src.items()]
    md += ["", "## Money per work type", "", "| type | phase | lines | money | share |", "|---|---|---|---|---|"]
    md += [f"| {k} | {INFO[k]['phase']} | {n} | {v:,.2f} | {v / tot:.1%} |" for k, (n, v) in sorted(per.items(), key=lambda x: INFO[x[0]]["order"])]
    if skipped:
        md += ["", "## Skipped (not scheduled)", ""] + [f"- {b['line']} {b['desc'][:70]}: {float(b['amount']):,.2f} ({r})" for b, r in skipped]
    if warn:
        md += ["", f"## Unit warnings ({len(warn)})", ""] + [f"- {x}" for x in warn[:60]]
    open(os.path.join(a.job, "typing.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print(f"{len(out)} lines typed, {len(skipped)} skipped, {len(warn)} unit warnings; " +
          ", ".join(f"{k} {n} lines {v / tot:.0%}" for k, (n, v) in src.items()))
    print(os.path.join(a.job, "lines.csv"))


if __name__ == "__main__":
    main()
