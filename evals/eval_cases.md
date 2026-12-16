# ClaimCheck eval cases (15)

Source: Squad 21 brief, Section 25. The same cases, with the customer messages, are in `golden_dataset.py`.

**Pass** = correct outcome + correct citation (policy and clause) + correct excess + no made-up clause. If any one fails, the case fails.
E15 passes when the agent asks a follow-up question and gives no outcome and no clause yet.

| ID | Policy | Incident | Expected outcome | Expected citation | Expected excess | Status |
|---|---|---|---|---|---|---|
| E01 | P1 | Car hit in car park, rear bumper cracked, found parked | Likely covered | P1, 4.2 Accidental Damage | $650 | ready |
| E02 | P1 | Phone stolen from unlocked car | Likely not covered | P1, 5.1 Theft from Unlocked Vehicle | none (no cover) | ready |
| E03 | P5 | Burst pipe, water damage to kitchen floor and contents | Likely covered | P5, 4.2 Water (Burst Pipe) | $750 building / $500 contents | ready |
| E04 | P1 | Brake pads worn out, no incident | Likely not covered | P1, 5.2 Wear and Tear | none (no cover) | ready |
| E05 | P3 | Water damage, user says "flood", cause unclear | Needs human review | P3, 5.2 Flood First 72 Hours | $750 if covered, otherwise none | ready |
| E06 | P1 | Hail damage to roof and bonnet | Likely covered | P1, 4.4 Hail and Storm | $650 | ready |
| E07 | P1 | Windscreen cracked by stone | Likely covered | P1, 4.5 Windscreen | **team to decide** | **undecided, not run** |
| E08 | P1 | Theft of car from locked garage | Likely covered | P1, 4.3 Theft | $650 | ready |
| E09 | P2 | Damaged own car, no other party | Likely not covered | P2, 3.2 Own Vehicle | none (no cover) | ready |
| E10 | P2 | Damaged someone else's fence | Likely covered | P2, 3.1 Third Party Property Damage | $500 | ready |
| E11 | P4 | Theft from locked home, TV stolen | Likely covered | P4, 4.2 Theft from Locked Home | $500 | ready |
| E12 | P4 | Theft from unlocked home | Likely not covered | P4, 5.2 Theft from Unlocked Home | none (no cover) | ready |
| E13 | P3 | Contents damaged in fire, building fine | Likely not covered | P3, 5.1 Contents | none (no cover under P3) | ready |
| E14 | P1 | Driver under 25, not listed, accident | **team to decide** | P1, 5.3 Driver Under 25 | none | **undecided, not run** |
| E15 | P1 | "My car is damaged", no details | Agent asks a follow-up | none yet | none | ready |

## Before E07 and E14 can run

The team writes the decision down, then in one edit: fills in `outcome` / `excess` for the case in `golden_dataset.py`,
sets its `status` to `"ready"`, and (for E07) changes P1 Clause 4.5 if the windscreen excess changes, then re-runs ingest.

## How the scores are counted

13 cases are scored now (E07 and E14 are skipped). Agent Quality points = pass rate in % / 5, up to 20
(brief Section 25), and they need 10+ cases and an eval report link. `python -m evals.run_evals` writes that report.

## Extra cases S01-S04 (not part of the 15, not in the pass rate)

Added 14 Dec 2026 after Venkat asked about a drowned car on P5. The customer's own property is not the kind the
selected policy insures. Expected answer (prompt v3): Likely not covered, no question first, citation
`<policy>, Definitions` with an exact quote of one of that policy's definitions, and no excess amount.

| Case | Policy | Incident | Expected outcome | Expected citation | Excess |
|---|---|---|---|---|---|
| S01 | P5 | Car drowned after driving into a lake | Likely not covered | P5, Definitions (Building or Contents) | none (no cover) |
| S02 | P3 | Hail dented the car parked in the driveway | Likely not covered | P3, Definitions (Building) | none (no cover) |
| S03 | P1 | Storm damaged the roof of the house | Likely not covered | P1, Definitions (Car) | none (no cover) |
| S04 | P1 | Laptop and TV stolen from a locked house | Likely not covered | P1, Definitions (Car) | none (no cover) |

Run them with `python -m evals.run_evals v3 1 --scope`, or after the 13 with `--with-scope`.
