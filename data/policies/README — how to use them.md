# ClaimCheck synthetic policies — ready to copy into the repo

Created Mon 7 Dec 2026, for the Week 1 build-plan job dated Mon 7 Dec in the Week 1 Design (Section 9): "Write the 5 synthetic policy files to Section 4, with the exact clause numbers and excesses" (owners in the design: Venkata + Navjot).

## Files

- `P1-motor-comprehensive.md` — Motor Comprehensive — Standard, excess $650
- `P2-motor-third-party-property.md` — Motor Third Party Property, excess $500
- `P3-home-building-only.md` — Home Building Only, excess $750
- `P4-home-contents-only.md` — Home Contents Only, excess $500
- `P5-home-building-contents-combined.md` — Home Building + Contents Combined, excess $750 building / $500 contents

All five are synthetic and invented, car + home only, no health — per Venkata's 6 Dec evening decisions. Each file uses the same headings the design requires for RAG ingest (Cover, Exclusions, Excess, Limits, Definitions — Design Section 7).

## How to use them

Copy these five files into the repo's `data/policies/` folder, then run the Chroma ingest (Tue 8 Dec job in the design). Do not commit them anywhere else, and do not add any real insurer names or real customer data.

## What was checked

Every eval case in Design Section 8 cites a clause that exists in these files, with the same excess:

- E01 P1 4.2 ($650), E02 P1 5.1, E03 P5 4.2 ($750/$500), E04 P1 5.2, E05 P3 5.2, E06 P1 4.4 ($650), E07 P1 4.5 ($650), E08 P1 4.3 ($650), E09 P2 3.2, E10 P2 3.1 ($500), E11 P4 4.2 ($500), E12 P4 5.2, E13 P3 5.1, E14 P1 5.3, E15 no citation (agent must ask a follow-up).

## Open decisions — do not change these silently

1. **E07 windscreen excess:** P1 Clause 4.5 uses the standard $650 excess. The design says the team should check whether a different windscreen excess applies. Do not run E07 until the team writes the decision down; if they change it, update P1 Clause 4.5 and eval E07 in the same edit.
2. **E14 driver under 25:** P1 Clause 5.3 excludes drivers under 25 who are not listed on the policy. The team must decide the expected answer (Likely not covered vs Needs human review) and write it down before running E14.
3. **Added clause numbers [ADDED]:** the design's table lists these exclusions but gives no clause number for them, so numbers were assigned and flagged in the files: P1 4.1 summary clause, P1 4.6 Third-Party Property Damage, P1 5.4 Flood First 72 Hours, P3 5.3 Gradual Water Damage, P4 5.3 Flood First 72 Hours. The team should confirm or renumber them.
4. **P5 renumbering [RENUMBERED]:** the design says P5 uses P3 numbers for building and P4 numbers for contents, but P3 4.1 and P4 4.1 are different clauses. In P5 the contents clauses are numbered 4.3–4.5 (pointing back to P4 4.1–4.3) so no number is used twice. Building clauses keep P3 numbers, so E03's citation (P5, 4.2) still matches. The team should confirm this or revert it.
5. **P2 third-party limit:** $20,000,000 per event is an invented demo figure in P2 Limits. No eval depends on it; the team may change it freely.
