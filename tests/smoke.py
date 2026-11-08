"""Smoke test on the bundled example (public Januaria tender BOQ, 628 lines): typing -> plan -> P6 XER.
Checks: every line typed, money to the cent, XER tables in P6 order, one task per activity, expenses = BOQ total, links valid.
Run from the repo root: py tests/smoke.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EX = os.path.join(ROOT, "examples", "januaria")
BOQ_TOTAL, LINES = 4338295.98, 628
fails = []


def check(ok, what):
    print(("PASS " if ok else "FAIL ") + what)
    if not ok:
        fails.append(what)


tmp = tempfile.mkdtemp()
for f in ("brief.csv", "decisions.csv", "answers.json"):
    shutil.copy(os.path.join(EX, f), tmp)
run = lambda *a: subprocess.run([sys.executable, *a], capture_output=True, text=True, cwd=ROOT)  # noqa: E731
r = run("scripts/apply_types.py", tmp, "--locations", "Site|Building")
check(r.returncode == 0, "apply_types: every line decided, money check passes")
import csv  # noqa: E402
L = list(csv.DictReader(open(os.path.join(tmp, "lines.csv"), encoding="utf-8-sig")))
check(len(L) == LINES, f"{len(L)} of {LINES} lines typed")
check(abs(sum(float(x["amount"]) for x in L) - BOQ_TOTAL) < 0.01, "typed money = BOQ total to the cent")
r = run("scripts/questions.py", tmp, "--start", "2026-01-05")
check(r.returncode == 0 and os.path.exists(os.path.join(tmp, "questions.md")), "planner questions written")
r = run("scripts/build.py", tmp)
check(r.returncode == 0, "build: plan + P6 export")
j = json.load(open(os.path.join(tmp, "schedule.json"), encoding="utf-8"))
check(abs(sum(a["amount"] for a in j["activities"]) - BOQ_TOTAL) < 0.01, f"{len(j['activities'])} activities carry all the money")
ids = {a["id"] for a in j["activities"]}
check(all(l["pred"] in ids and l["succ"] in ids for l in j["links"]), f"{len(j['links'])} links all point at real activities")
T, cur = {}, None
for line in open(os.path.join(tmp, "schedule.xer"), encoding="cp1252", newline="").read().split("\r\n"):
    c = line.split("\t")
    if c[0] == "%T":
        cur = c[1]
        T[cur] = []
    elif c[0] == "%F":
        T[cur].append(c[1:])
    elif c[0] == "%R":
        T[cur].append(dict(zip(T[cur][0], c[1:])))
check(list(T) == ["CURRTYPE", "OBS", "PROJECT", "CALENDAR", "PROJWBS", "TASK", "PROJCOST", "TASKPRED"], "XER tables in P6 23.12 order")
check(len(T["TASK"]) - 1 == len(j["activities"]), "one P6 task per activity")
check(abs(sum(float(x["target_cost"]) for x in T["PROJCOST"][1:]) - BOQ_TOTAL) < 0.02, "P6 expenses = BOQ total")
check(len(T["TASKPRED"]) - 1 == len(j["links"]), "one P6 relationship per link")
check(T["CALENDAR"][1]["clndr_type"] == "CA_Project", "project calendar (P6 drops a global one on import)")
shutil.rmtree(tmp, ignore_errors=True)
print(f"\n{'ALL PASS' if not fails else str(len(fails)) + ' FAILED'}")
sys.exit(1 if fails else 0)
