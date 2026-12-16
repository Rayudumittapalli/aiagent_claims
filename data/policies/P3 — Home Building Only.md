# P3 — Home Building Only (SYNTHETIC)

**Policy ID:** P3
**Type:** Home
**Standard excess:** $750 — see Clause 6.1
**Status:** SYNTHETIC, invented for the ClaimCheck demo (Squad 21). No real insurer, no real customer data. All amounts in AUD, invented for the demo. General information only, not financial or legal advice.

Source: ClaimCheck Week 1 Design, Section 4 (policy table and clause numbers) and Section 8 (eval cases E05, E13). Clause numbers 4.1, 4.2, 5.1, 5.2 and 6.1 are exactly as listed in the design. One clause number was added because the design's table lists the exclusion but gives no clause number for it — flagged with **[ADDED]** below; the team should confirm or renumber it, and update the evals in the same edit if it changes.

---

## Cover

### Clause 4.1 — Building: Fire and Storm
Damage to the building caused by fire or storm is covered, subject to the $750 excess.

### Clause 4.2 — Building: Water (Burst Pipe)
Damage to the building caused by water escaping from a burst pipe is covered, subject to the $750 excess.

## Exclusions

### Clause 5.1 — Exclusions: Contents
Damage to contents is not covered under this policy. This policy covers the building only.
*Eval: E13 — contents damaged in a fire, building fine, user asks for contents cover: Likely not covered under P3.*

### Clause 5.2 — Exclusions: Flood First 72 Hours
Damage caused by flood is not covered during the first 72 hours of cover under this policy.
*Eval: E05 — water damage where the user says "flood" and the cause is unclear (storm surge or flood): Needs human review — cite this clause and escalate, do not decide. $750 excess if covered.*

### Clause 5.3 — Exclusions: Gradual Water Damage **[ADDED]**
Damage caused by gradual water damage, such as a slow leak over time, is not covered. This exclusion is listed in the design's table for P3 but has no clause number in the design; the team should confirm the number.

## Excess

### Clause 6.1 — Excess
The standard excess is $750 per claim. The excess applies to each covered event in Section 4, and does not apply where there is no cover under Section 5.

## Limits
There is no separate sub-limit in this synthetic policy beyond the excess and the cover stated in each clause above.

## Definitions
- **Building:** the home building listed on the policy schedule, including its fixed structures and fixtures.
- **Contents:** household items inside the building that are not part of the building itself.
- **Excess:** the amount you pay towards each claim, before the insurer pays the rest.
- **Flood:** the covering of normally dry land by water that has escaped or been released from a lake, river, creek, reservoir, canal or dam.
- **Burst pipe:** a pipe that has suddenly split or broken, causing water to escape.
