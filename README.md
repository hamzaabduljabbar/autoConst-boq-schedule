# BOQ to P6 Schedule

**A priced Bill of Quantities in. A first-draft, cost-loaded Primavera P6 schedule out: activities by trade and location, logic learnt from 73 real P6 schedules, the BOQ money on every activity.**

Starting a programme from a BOQ is usually manual: decide the activities, the floors, the order, link them, then cost-load every one. This skill drafts that first pass with Claude doing the reading, shows its reasoning for every line and every link, and leaves the dates to the planner.

Works as a Claude skill (Claude Code / Claude desktop). Same honesty rule as the other AutoConst tools: every number traceable, nothing guessed silently.

---

## Real results

| Test | Result |
|---|---|
| Public Brazilian tender BOQ (Januaria, 628 lines, Portuguese) | 41 activities, 89 links, R$ 4,338,295.98 placed to the cent (bundled in `examples/`) |
| A planner's public case-study BOQ (22 lines) | 22/22 lines on the same activity the planner chose; keyword matching alone 15/22 |
| Real P6 import (P6 Professional 25) | imports with WBS, links, expenses (qty, unit, price); after scheduling, every checked date = the engine's |
| Logic, 17 held-out real schedules | 75-80% of the real links hold in the draft |
| Overall length, same 17 | right (0.75-1.33x) for 4-6 of 17 on its own; 17 of 17 with the planner's contract period |

**Not a cash-flow forecast.** On its own the draft's monthly curve was no closer to the real one than a plain S-curve. It does the typing, linking and cost-loading; the planner sets the dates.

---

## How it works

1. **Read the BOQ** - `py scripts/read_boq.py boq.xlsx --out outputs/job`. xlsx or csv, English / Portuguese / Spanish headers, chapter path from item numbers or heading rows. Writes `brief.csv` + `types.md`.
2. **Claude types every line** - to a trade and a location, with a reason, in `decisions.csv` (rules per line, per chapter, or per section number). `py scripts/apply_types.py outputs/job --locations "Site|Building"` stops on anything undecided and checks the money to the cent.
3. **Planner questions** - `py scripts/questions.py outputs/job --start 2026-01-05` writes `questions.md` + `answers.json`: start, working week, currency, locations and layout, contract period, three durations you know, which site works go early, typing points to confirm.
4. **Build** - `py scripts/build.py outputs/job` writes `schedule.csv`, `report.md` and `schedule.xer`.
5. **Import** - P6: File > Import > Primavera PM (XER) > Create New Project, then Tools > Schedule (F9).

Full instructions for Claude: [SKILL.md](SKILL.md).

## Install

```
git clone https://github.com/hamzaabduljabbar/autoConst-boq-schedule
```
Copy (or link) the folder into your Claude skills folder (`~/.claude/skills/boq-schedule`), then ask Claude: *"draft a P6 schedule from this BOQ"*. Python 3.9+, no packages needed. Check it: `py tests/smoke.py`.

## Limits
- Text BOQs only (no scanned PDFs). One activity per trade per location; the planner splits finer.
- Rates and logic come from 73 publicly available P6 schedules, mostly buildings; civil/infrastructure untested.
- Durations are about 2x off on a single activity until the planner gives three; the report says when they are uncalibrated.

## License
AutoConst Source Available License - free to use, not to resell. See [LICENSE](LICENSE).

Built by Hamza Jabbar / AutoConst - [hamzajabbar.online](https://hamzajabbar.online)
