# Planner questions: Januaria draft

The BOQ gives the work, the money and where it sits (628 lines, 4,338,295.98). It does not give the time. These answers do. Leave one blank and the draft keeps its default, marked as unconfirmed.

First draft with no answers: 40 activities, 2026-01-05 to 2027-02-17 (about 13.4 months, 6-day week).

## 1. Start date, working week, currency

- Start date? (suggested: 2026-01-05)
- Working days per week: 5, 6 or 7? (the draft used 6)
- BOQ currency code and symbol, e.g. SAR / S.R, BRL / R$ (P6 shows it on every cost)

## 2. Locations and how they run

- The lines sit in: Site, Building. Right names, right order (lowest floor first)?
- Site / outside the building: **Site**. Set-up runs first there, external works after the structure. Right?
- Layout: **floors**. floors = the structure climbs floor by floor and finishes follow it up; blocks = separate buildings or zones whose crews move from one to the next.
- Which locations run side by side? e.g. `A,B|C` = A and B together, then C. (blank = one after another)
- Split a large floor into work zones? (number, or `auto`; default 1)

## 3. Overall length

- Contract period in months? The first draft runs about 13.4 months.
  Why it matters: in a test on 17 real schedules, the draft's own length was within 0.75-1.33x of the real job for only 4-6 of 17; with the planner's length it was 17 of 17.

## 4. Three durations you know

- **steel frame** (structure, 257,151 = 6% of the money): draft 28 working days per location. How long does one location take on your jobs?
- **roof** (envelope / finishes, 311,492 = 7% of the money): draft 5 working days per location. How long does one location take on your jobs?
- **wiring** (services, 163,836 = 4% of the money): draft 80 working days per location. How long does one location take on your jobs?
  Why it matters: durations from real schedules are off by about 2.25x on a typical line; three planner durations bring that to about 1.76x and the rest of the draft scales with them.

## 5. Site works: early or after the building's structure?

- **drainage pipe** on Site (35,085): after set-up (early), or after the structure (default)?
- **external paving** on Site (84,574): after set-up (early), or after the structure (default)?
- **fence** on Site (191,358): after set-up (early), or after the structure (default)?
- **landscape** on Site (33,222): after set-up (early), or after the structure (default)?
- **tank** on Site (26,461): after set-up (early), or after the structure (default)?
  e.g. a boundary wall is often built early for security; paving and landscaping usually go last.

## 6. Typing points to confirm

- VIGAS INCLUINDO BALDRAME: single-storey building, mostly ground beams; any top-of-wall beams are in here too - planner may split (10 lines, 234,964)
- stormwater network, inspection boxes; downpipes 13.1.1/13.1.2/13.1.5 go up after the roof - planner may split (17 lines, 35,085)

## What this draft is and is not

A first-draft programme: activities by trade and location, logic from real schedules, the BOQ money loaded on every activity, opening in Primavera P6. The planner owns the dates: in testing, the draft's month-by-month cash curve was no better than a plain S-curve, so do not use it as a cash-flow forecast until the planner has set the durations and sequence.
