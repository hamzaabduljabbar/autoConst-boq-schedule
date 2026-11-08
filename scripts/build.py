#!/usr/bin/env python3
"""Planner's answers.json -> draft schedule (plan.py) -> P6 XER (export.py).

Usage: py scripts/build.py outputs/<job>

answers.json (from questions.py, edited by the planner):
  project, start (YYYY-MM-DD), week (5/6/7), currency [code, symbol],
  locations [list, site first then lowest floor up], site, layout floors|blocks, waves ("A,B|C"),
  target_months (number or null), anchors {type: days or null}, site_early [types], zones ("1" or "auto")
Blank answers keep the engine's default; report.md says which answers were given.
"""
import csv
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    job = sys.argv[1]
    A = json.load(open(os.path.join(job, "answers.json"), encoding="utf-8"))
    week = int(A.get("week") or 6)
    if not A.get("start"):
        raise SystemExit("stopped: answers.json needs a start date (YYYY-MM-DD)")
    locs = [w for w in A.get("locations") or [] if w]
    if not locs:
        raise SystemExit("stopped: answers.json needs the locations")
    cmd = [sys.executable, os.path.join(HERE, "plan.py"), os.path.join(job, "lines.csv"), "--locations", "|".join(locs),
           "--start", A["start"], "--week", str(week), "--out", job, "--project", A.get("project") or "Draft schedule",
           "--layout", A.get("layout") or "floors", "--zones", str(A.get("zones") or "1")]
    if A.get("site"):
        cmd += ["--site", A["site"]]
    if A.get("waves"):
        cmd += ["--waves", A["waves"]]
    if A.get("site_early"):
        cmd += ["--site-early", ",".join(A["site_early"])]
    if A.get("target_months"):
        cmd += ["--target-days", str(round(float(A["target_months"]) * week * 52 / 12))]
    given = {k: v for k, v in (A.get("anchors") or {}).items() if v}
    if given:
        p = os.path.join(job, "anchors.csv")
        with open(p, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["type", "days"])
            w.writerows(given.items())
        cmd += ["--anchors", p]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stdout + r.stderr)
    ex = [sys.executable, os.path.join(HERE, "export.py"), os.path.join(job, "schedule.json")]
    cur = [c for c in (A.get("currency") or []) if c]
    if cur:
        ex += ["--currency"] + cur[:2]
    r2 = subprocess.run(ex, capture_output=True, text=True)
    if r2.returncode:
        raise SystemExit(r2.stdout + r2.stderr)
    answered = [k for k, ok in [("start", A.get("start")), ("week", A.get("week")), ("locations", locs), ("layout", A.get("layout")),
                                ("waves", A.get("waves")), ("overall length", A.get("target_months")), ("durations", given),
                                ("early site works", A.get("site_early")), ("currency", cur)] if ok]
    with open(os.path.join(job, "report.md"), "a", encoding="utf-8") as f:
        f.write("\n## Planner's answers used\n\n" + ", ".join(answered) + "\n" +
                ("" if given else "\nNo planner durations given: durations are uncalibrated (typically about 2x off on a line).\n") +
                ("" if A.get("target_months") else "No overall length given: the job length is the engine's own, not the planner's.\n"))
    print(r.stdout.strip())
    print(r2.stdout.strip())


if __name__ == "__main__":
    main()
