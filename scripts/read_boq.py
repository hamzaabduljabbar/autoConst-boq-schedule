#!/usr/bin/env python3
"""BOQ (xlsx or csv, English / Portuguese / Spanish headers) -> brief.csv for Claude to type, plus types.md (the vocabulary).

Usage: py scripts/read_boq.py <boq.xlsx|boq.csv> --out outputs/<job> [--sheet NAME]

brief.csv: line, chapter, desc, unit, qty, amount, guess, status
  chapter = the heading path above the line ("FUNDACOES > SAPATAS"), from item numbers (1, 1.2, 1.2.3) or text rows
  guess   = keyword guess of the work type (worktypes.py); status auto = keyword hit whose unit fits and agrees
            with the chapter, open = Claude must decide.
Claude then writes decisions.csv (see types.md) and runs apply_types.py.
"""
import argparse
import csv
import os
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from worktypes import INFO, TYPES, classify, unit_of  # noqa: E402

HDR = [  # checked in this order; a cell takes the first role it matches
    ("desc", r"desc|particular|scope of work|specification|designa|concepto|resumen|servi[cç]o$"),
    ("title", r"main title|heading|^title|section|trade|cap[ií]tulo|chapter"),
    ("unit", r"^\s*(unit|uom|u\.o\.m|und|unid|unidade|ud|un)\.?\s*$"),
    ("qty", r"^\s*(qty|quant|cant|qnty|medi)"),
    ("rate", r"^\s*rate|unit\w*\s*(rate|price|cost)|pre[cç]o\s*unit|precio|valor\s*unit|^\s*price"),
    ("amount", r"amount|total|importe|valor|value"),
    ("ref", r"^\s*(sn|s\.n|no\.?|item|item\s*no|ref|#|sr|line|n[º°o]\.?)\s*$"),
]
HDR = [(k, re.compile(p, re.I)) for k, p in HDR]
IGNORE = re.compile(r"activity|atividade|type of work|wbs|check|%", re.I)  # columns a planner adds: never read the answer
TOTAL = re.compile(r"^\s*((grand|sub)[\s-]*total|total\b|soma|valor (bdi|or[cç]amento|total)|carried|brought forward|"
                   r"to collection|collection|bdi\b)", re.I)
ITEMNO = re.compile(r"^\s*\d+(\.\d+)*\.?\s*$")


def xlsx_rows(path, only=None):
    """Cell values of each sheet as [(name, rows)] straight from the xlsx XML (fast on bloated tender files)."""
    NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    RNS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    z = zipfile.ZipFile(path)
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        shared = ["".join(t.text or "" for t in si.iter(NS + "t")) for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(NS + "si")]
    rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
    out = []
    for sh in ET.fromstring(z.read("xl/workbook.xml")).iter(NS + "sheet"):
        if only and sh.get("name") != only:
            continue
        t = rels[sh.get(RNS + "id")].lstrip("/")
        grid = {}
        for row in ET.fromstring(z.read(t if t.startswith("xl/") else "xl/" + t)).iter(NS + "row"):
            r = int(row.get("r"))
            for c in row.iter(NS + "c"):
                col = 0
                for ch in c.get("r"):
                    if ch.isalpha():
                        col = col * 26 + ord(ch.upper()) - 64
                v, typ = c.find(NS + "v"), c.get("t")
                if typ == "s" and v is not None:
                    val = shared[int(v.text)]
                elif typ == "inlineStr":
                    val = "".join(x.text or "" for x in c.iter(NS + "t"))
                elif typ == "str":
                    val = v.text if v is not None else None
                elif typ in ("e", "b"):
                    val = None
                elif v is not None and v.text is not None:
                    val = float(v.text)
                else:
                    val = None
                if val not in (None, ""):
                    grid.setdefault(r, {})[col - 1] = val
        w = max((max(c) + 1 for c in grid.values()), default=0)
        out.append((sh.get("name"), [[grid.get(i, {}).get(j) for j in range(w)] for i in range(1, max(grid, default=0) + 1)]))
    return out


def num(v):
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v or "").strip().replace(" ", "")
    if not s:
        return None
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?|-?\d+,\d+", s):  # 1.234,56 or 12,5 (pt/es)
        s = s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def text(v):
    return re.sub(r"\s+", " ", str(v)).strip() if v is not None else ""


def find_header(rows):
    for i, r in enumerate(rows[:60]):
        found = {}
        for j, c in enumerate(r):
            s = text(c)
            if not s or IGNORE.search(s):
                continue
            for k, rx in HDR:
                if k not in found and rx.search(s):
                    found[k] = j
                    break
        if "desc" in found and "qty" in found and ("amount" in found or "rate" in found):
            return i, found
    return None, {}


def read(path, sheet=None):
    if path.lower().endswith(".csv"):
        sheets = [("csv", [list(r) for r in csv.reader(open(path, encoding="utf-8-sig"))])]
    else:
        sheets = xlsx_rows(path, sheet)
    for name, rows in sheets:
        h, col = find_header(rows)
        if h is None:
            continue
        g = lambda r, k: r[col[k]] if k in col and col[k] < len(r) else None  # noqa: E731
        lines, stack, seen = [], {}, set()
        for n, r in enumerate(rows[h + 1:], start=h + 2):
            ref, desc, title = text(g(r, "ref")), text(g(r, "desc")), text(g(r, "title"))
            qty, rate, amt = num(g(r, "qty")), num(g(r, "rate")), num(g(r, "amount"))
            words = [text(c) for j, c in enumerate(r) if isinstance(c, str) and num(c) is None and j != col.get("ref") and text(c)]
            label = desc or (words[0] if words else "")
            if qty is None and (TOTAL.match(label) or TOTAL.match(ref)):  # subtotal row; a priced "TOTAL STEEL DOORS" line stays
                continue
            if amt is None and qty is not None and rate is not None:
                amt = qty * rate
            if not desc or qty is None or amt is None:  # a heading (chapter / sub-chapter) or a note
                if label and len(label) <= 140 and not re.match(r"^(obs|nota|note)", label, re.I):
                    depth = ref.count(".") + 1 if ITEMNO.match(ref) else 9
                    stack = {d: t for d, t in stack.items() if d < depth}
                    stack[depth] = label
                continue
            if title:  # planner layout: heading in its own column
                stack = {1: title}
            line = ref or f"row {n}"
            if line in seen:
                line = f"{line} (row {n})"
            seen.add(line)
            lines.append({"line": line, "chapter": " > ".join(stack[d] for d in sorted(stack)), "desc": desc,
                          "unit": text(g(r, "unit")), "qty": qty, "amount": round(amt, 2)})
        if lines:
            return name, col, lines
    raise SystemExit(f"{path}: no BOQ header found (need description + quantity + amount or rate columns)")


def guess(l):
    k = classify(l["desc"])
    c = classify(l["chapter"].split(" > ")[-1]) or classify(l["chapter"])
    if not k:
        return c, "open"
    u = INFO[k]["unit"]
    fits = not u or unit_of(l["unit"]) == u or (u == "t" and unit_of(l["unit"]) == "kg")
    return k, "auto" if fits and (not c or c == k) else "open"


TYPES_MD = r"""# Work types for decisions.csv

Write `decisions.csv` with columns **key,type,locations,reason**.

- **key** = a `line` from brief.csv, or `chapter=<start of the chapter path>` to cover every line whose chapter path starts with it
  (case and accents ignored), e.g. `chapter=FUNDACOES` or `chapter=FUNDACOES > CONCRETO ARMADO PARA BLOCOS`.
  Or `id~=<regex>` over line ids when the item numbers carry the structure (e.g. `id~=(^|\s)02\.16\.` = section 02.16).
  Write general rules first and exceptions after them: a later id/chapter rule overrides an earlier one;
  a rule naming one line always wins; any rule beats the keyword guess.
- **type** = one type below, or `skip` for money that is not work on site (contingency, design fees already paid, BDI shown as a line).
  Skipped money is reported, never silently dropped.
- **locations** = where the line is built, from the job's locations, joined with `|` (e.g. `GF|FF`). Blank = spread over every location.
  Use the site/external location for site set-up, external works, fences, landscaping.
- **reason** = a few words a planner can check ("chapter is COBERTURA; telha = roof sheeting").

Lines with status `auto` keep their guess unless you override them; read them anyway, keyword guesses are wrong on some wording.
Reinforced concrete: fold formwork, rebar and pour of one element into that element's type (footing, column, slab...),
unless the BOQ prices rebar or formwork as one job-wide trade. Say in the reason anything a planner may want to split.

Every `open` line must be covered by a rule, or apply_types.py stops and lists it.

| type | phase | unit | default order |
|---|---|---|---|
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("boq")
    ap.add_argument("--out", required=True)
    ap.add_argument("--sheet")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    sheet, col, lines = read(a.boq, a.sheet)
    for l in lines:
        l["guess"], l["status"] = guess(l)
    p = os.path.join(a.out, "brief.csv")
    with open(p, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, ["line", "chapter", "desc", "unit", "qty", "amount", "guess", "status"])
        w.writeheader()
        w.writerows(lines)
    md = TYPES_MD + "".join(f"| {k} | {ph} | {u or '-'} | {o} |\n" for k, ph, o, u, _ in TYPES)
    open(os.path.join(a.out, "types.md"), "w", encoding="utf-8").write(md)
    tot = sum(l["amount"] for l in lines)
    auto = [l for l in lines if l["status"] == "auto"]
    print(f"sheet '{sheet}', columns {col}")
    print(f"{len(lines)} lines, total {tot:,.2f}; keyword guess fits {len(auto)} lines ({sum(l['amount'] for l in auto) / tot:.0%} of money), "
          f"{len(lines) - len(auto)} open; {len({l['chapter'] for l in lines})} chapters")
    print(p)


if __name__ == "__main__":
    main()
