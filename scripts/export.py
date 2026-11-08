#!/usr/bin/env python3
"""Draft schedule.json -> a cost-loaded Primavera P6 XER (one expense per activity).

Usage: py scripts/export.py outputs/<job>/schedule.json
"""
import datetime as dt
import json
import os
import sys

PHASE = {"preliminaries": "Preliminaries", "substructure": "Structure", "superstructure": "Structure", "envelope": "Finishes",
         "finishes": "Finishes", "services": "MEP", "handover": "Handover"}


def xer(j):
    """XER in the exact table layout of a real P6 23.12 export (field lists and defaults in data/xer_template.json).
    Project, calendar, WBS, activities, links, and one expense per activity carrying its BOQ money."""
    import base64
    import uuid
    TM = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "xer_template.json"), encoding="utf-8"))
    guid = lambda: base64.b64encode(uuid.uuid4().bytes).decode()[:22].replace("+", "-").replace("/", "_")  # noqa: E731
    out = [chr(9).join(["ERMHDR", "23.12", dt.date.today().isoformat(), "Project", "ADMIN", "AutoConst", "dbxDatabaseNoName", "Project Management", j.get("currency", "USD")])]

    def table(name, rows, keep_default=True):
        t = TM[name]
        out.append("%T	" + name)
        out.append("%F	" + "	".join(t["fields"]))
        for r in rows:
            base = dict(t.get("default", {})) if keep_default else {}
            base.update({k: v for k, v in r.items()})
            out.append("%R	" + "	".join(str(base.get(f, "")) for f in t["fields"]))

    def qty_of(a):  # the activity's main BOQ quantity and unit, so P6 shows e.g. 168 m3 at the unit price
        q = {u: v for u, v in a.get("qty", {}).items() if u and v > 0}
        if not q:
            return 1.0, ""
        u = max(q, key=q.get)
        return q[u], u

    P, C, OBS = 9001, 9001, TM["OBS"]["rows"][0]["obs_id"]
    st, fin = j["start"] + " 00:00", max(a["finish"] for a in j["activities"]) + " 17:00"
    cur = j.get("currency", "USD")
    rows_c = [r for r in TM["CURRTYPE"]["rows"] if r["curr_short_name"] == cur] or [{**[r for r in TM["CURRTYPE"]["rows"] if r["curr_short_name"] == "USD"][0],
                                                                                     "curr_short_name": cur, "curr_type": cur, "curr_symbol": j.get("currency_symbol", cur)}]
    table("CURRTYPE", [{**rows_c[0], "curr_id": 1, "base_exch_rate": 1}], False)
    table("OBS", TM["OBS"]["rows"], False)
    short = "".join(ch for ch in j["project"].upper().replace(" ", "-") if ch.isalnum() or ch == "-")[:20] or "AUTOCONST"
    table("PROJECT", [{"proj_id": P, "proj_short_name": short, "clndr_id": C, "plan_start_date": st, "last_recalc_date": st, "scd_end_date": fin,
                       "add_date": st, "plan_end_date": "", "guid": guid(), "add_by_name": "AutoConst", "last_schedule_date": st, "fcst_start_date": "",
                       "last_checksum": "", "task_code_prefix": "", "sum_base_proj_id": "", "source_proj_id": "", "orig_proj_id": "", "acct_id": "",
                       "base_type_id": "", "fintmpl_id": "", "location_id": "", "last_fin_dates_id": ""}])
    days = "".join(f"(0||{i}()({'(0||0(s|08:00|f|16:00)())' if (i + 5) % 7 < j['week'] else ''}))" for i in range(1, 8))
    table("CALENDAR", [{"clndr_id": C, "default_flag": "N", "clndr_name": f"AutoConst {j['week']}-day week", "proj_id": P, "base_clndr_id": "",
                        "last_chng_date": dt.date.today().isoformat() + " 00:00", "clndr_type": "CA_Project", "day_hr_cnt": 8, "week_hr_cnt": 8 * j["week"],
                        "month_hr_cnt": round(8 * j["week"] * 4.3), "year_hr_cnt": 8 * j["week"] * 52, "rsrc_private": "N",
                        "clndr_data": f"(0||CalendarData()((0||DaysOfWeek()(" + days + "))(0||VIEW(ShowTotal|N)())(0||Exceptions()())))"}])
    wbs, rows = {}, [{"wbs_id": 90000, "proj_id": P, "obs_id": OBS, "seq_num": 0, "proj_node_flag": "Y", "status_code": "WS_Open",
                      "wbs_short_name": short, "wbs_name": j["project"], "parent_wbs_id": "", "guid": guid()}]
    for a in j["activities"]:
        for key in ((a["loc"],), (a["loc"], PHASE.get(a["phase"], a["phase"]))):
            if key not in wbs:
                wbs[key] = 90001 + len(wbs)
                rows.append({"wbs_id": wbs[key], "proj_id": P, "obs_id": OBS, "seq_num": len(rows), "proj_node_flag": "N", "status_code": "WS_Open",
                             "wbs_short_name": key[-1][:20], "wbs_name": key[-1], "parent_wbs_id": wbs.get(key[:-1], 90000), "guid": guid()})
    table("PROJWBS", rows)
    tid = {a["id"]: 800000 + i for i, a in enumerate(j["activities"])}
    trows = []
    for a in j["activities"]:
        s0, f0, h = a["start"] + " 08:00", a["finish"] + " 16:00", a["days"] * 8
        trows.append({"task_id": tid[a["id"]], "proj_id": P, "wbs_id": wbs[(a["loc"], PHASE.get(a["phase"], a["phase"]))], "clndr_id": C,
                      "task_code": a["id"], "task_name": a["name"], "task_type": "TT_Task", "duration_type": "DT_FixedDUR2", "status_code": "TK_NotStart",
                      "complete_pct_type": "CP_Drtn", "total_float_hr_cnt": a["float"] * 8, "free_float_hr_cnt": "", "remain_drtn_hr_cnt": h, "target_drtn_hr_cnt": h,
                      "early_start_date": s0, "early_end_date": f0, "late_start_date": "", "late_end_date": "", "restart_date": s0, "reend_date": f0,
                      "target_start_date": s0, "target_end_date": f0, "rem_late_start_date": "", "rem_late_end_date": "", "guid": guid(),
                      "create_date": st, "update_date": st, "create_user": "AutoConst", "update_user": "AutoConst"})
    table("TASK", trows)
    table("PROJCOST", [{"cost_item_id": 700000 + i, "proj_id": P, "task_id": tid[a["id"]], "cost_name": (a["id"] + " BOQ " + ",".join(map(str, a["lines"])))[:100],
                        "act_cost": "0.00", "cost_per_qty": f"{a['amount'] / qty_of(a)[0]:.4f}", "remain_cost": f"{a['amount']:.2f}", "target_cost": f"{a['amount']:.2f}",
                        "cost_load_type": "CL_Uniform", "auto_compute_act_flag": "N", "target_qty": f"{qty_of(a)[0]:.3f}", "qty_name": qty_of(a)[1], "cost_descr": a["name"]}
                       for i, a in enumerate(j["activities"]) if a["amount"]], False)
    table("TASKPRED", [{"task_pred_id": 600000 + i, "task_id": tid[l["succ"]], "pred_task_id": tid[l["pred"]], "proj_id": P, "pred_proj_id": P,
                        "pred_type": "PR_" + l["type"], "lag_hr_cnt": l["lag"] * 8, "comments": "", "float_path": "", "aref": "", "arls": ""}
                       for i, l in enumerate(j["links"])])
    nl = chr(13) + chr(10)
    return nl.join(out + ['%E']) + nl


def main():
    p = sys.argv[1]
    j = json.load(open(p, encoding="utf-8"))
    if "--currency" in sys.argv:  # e.g. --currency SAR "S.R": the BOQ's currency code and symbol
        i = sys.argv.index("--currency")
        j["currency"] = sys.argv[i + 1]
        j["currency_symbol"] = sys.argv[i + 2] if len(sys.argv) > i + 2 else sys.argv[i + 1]
    d = os.path.dirname(p)
    open(os.path.join(d, "schedule.xer"), "w", encoding="cp1252", errors="replace", newline="").write(xer(j))
    print(os.path.join(d, "schedule.xer"))


if __name__ == "__main__":
    main()
