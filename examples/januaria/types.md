# Work types for decisions.csv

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
| site_running | running | - | 0 |
| mobilisation | preliminaries | - | 1 |
| excavation | substructure | m3 | 10 |
| blinding | substructure | m3 | 15 |
| waterproofing | substructure | m2 | 25 |
| footing | substructure | m3 | 20 |
| tie_beam | substructure | m3 | 22 |
| neck_column | substructure | m3 | 21 |
| backfill | substructure | m3 | 30 |
| sog | substructure | m3 | 35 |
| column | superstructure | m3 | 40 |
| slab | superstructure | m3 | 45 |
| rebar | superstructure | t | 44 |
| formwork | superstructure | m2 | 43 |
| steel_frame | superstructure | t | 46 |
| roof | envelope | m2 | 52 |
| masonry | envelope | m2 | 50 |
| plaster | finishes | m2 | 60 |
| screed | finishes | m2 | 62 |
| tiling | finishes | m2 | 70 |
| painting | finishes | m2 | 80 |
| ceiling | finishes | m2 | 72 |
| doors | finishes | nr | 75 |
| windows | finishes | nr | 65 |
| joinery | finishes | nr | 78 |
| drainage_pipe | services | m | 26 |
| water_pipe | services | m | 55 |
| hvac | services | nr | 66 |
| sanitary | services | nr | 82 |
| water_heater | services | nr | 83 |
| conduit | services | m | 47 |
| wiring | services | m | 64 |
| light_fixture | services | nr | 84 |
| wiring_device | services | nr | 85 |
| panel_board | services | nr | 81 |
| fire | services | nr | 68 |
| data | services | m | 67 |
| lightning | services | m | 69 |
| gas | services | m | 71 |
| tank | services | nr | 63 |
| external_paving | external | m2 | 86 |
| fence | external | m | 87 |
| landscape | external | m2 | 88 |
| testing | handover | - | 90 |
