# P1 — Motor Comprehensive — Standard (SYNTHETIC)

**Policy ID:** P1
**Type:** Car (motor)
**Standard excess:** $650 — see Clause 6.1
**Status:** SYNTHETIC, invented for the ClaimCheck demo (Squad 21). No real insurer, no real customer data. All amounts in AUD, invented for the demo. General information only, not financial or legal advice.

Source: ClaimCheck Week 1 Design, Section 4 (policy table and clause numbers) and Section 8 (eval cases E01, E02, E04, E06, E07, E08, E14, E15). Clause numbers 4.2–6.1 are exactly as listed in the design. Two clause numbers were added because the design's table lists the exclusion but gives no clause number for it — flagged with **[ADDED]** below; the team should confirm or renumber them, and update the evals in the same edit if they change.

---

## Cover

### Clause 4.1 — What this policy covers (summary) **[ADDED]**
This policy covers your car for accidental damage, theft, hail and storm, windscreen damage, and damage you cause to someone else's property, as set out in Clauses 4.2–4.6 below, subject to the exclusions in Section 5 and the excess in Clause 6.1.

### Clause 4.2 — Accidental Damage
Accidental damage to your car is covered, subject to the $650 excess.
*Eval: E01 — car hit in a car park, rear bumper cracked, found parked: Likely covered, $650 excess.*

### Clause 4.3 — Theft
Theft of your car is covered where the vehicle was locked at the time of the theft, subject to the $650 excess. You must report the theft to the police.
*Eval: E08 — theft of car from a locked garage: Likely covered, $650 excess.*

### Clause 4.4 — Hail and Storm
Damage to your car caused by hail or storm is covered, subject to the $650 excess.
*Eval: E06 — hail damage to roof and bonnet: Likely covered, $650 excess.*

### Clause 4.5 — Windscreen
Damage to your windscreen is covered, subject to the standard $650 excess.
**Open team decision (E07):** the design notes the team should check whether a different windscreen excess applies. Until the team writes it down, this file uses the standard $650 excess. Do not run eval E07 until that decision is recorded.

### Clause 4.6 — Third-Party Property Damage **[ADDED]**
Damage you cause to someone else's property while using your car is covered, subject to the $650 excess. This clause number is not in the design's clause list (the design's table lists third-party property as key cover for P1); the team should confirm the number.

## Exclusions

### Clause 5.1 — Exclusions: Theft from Unlocked Vehicle
Theft from your car is not covered where the vehicle was unlocked at the time of the theft.
*Eval: E02 — phone stolen from an unlocked car: Likely not covered.*

### Clause 5.2 — Exclusions: Wear and Tear
Damage or failure caused by wear and tear, gradual deterioration, or lack of maintenance is not covered.
*Eval: E04 — brake pads worn out, no incident: Likely not covered.*

### Clause 5.3 — Exclusions: Driver Under 25
Damage is not covered where the driver at the time of the incident was under 25 years of age and is not listed on the policy.
**Open team decision (E14):** the design says the team must decide the expected answer for this case (Likely not covered vs Needs human review) and write it down before running eval E14. Do not run E14 until that decision is recorded.

### Clause 5.4 — Exclusions: Flood in First 72 Hours **[ADDED]**
Damage caused by flood is not covered during the first 72 hours of cover under this policy. This exclusion is listed in the design's table for P1 but has no clause number in the design; the team should confirm the number.

## Excess

### Clause 6.1 — Excess
The standard excess is $650 per claim. The excess applies to each covered event in Section 4, and does not apply where there is no cover under Section 5.

## Limits
There is no separate sub-limit in this synthetic policy beyond the excess and the cover stated in each clause above. If the team adds a limit (for example, a third-party property limit), write it here and update any eval that depends on it.

## Definitions
- **Car:** the vehicle listed on the policy schedule.
- **Excess:** the amount you pay towards each claim, before the insurer pays the rest.
- **Flood:** the covering of normally dry land by water that has escaped or been released from a lake, river, creek, reservoir, canal or dam.
- **Wear and tear:** gradual deterioration through normal use, age, or lack of maintenance.
- **Listed driver:** a driver named on the policy schedule.
