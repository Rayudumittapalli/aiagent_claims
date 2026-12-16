"""The demo flow, end to end with the real LLM (needs a key): motor accidental damage on P1, then the FNOL draft.

    python -m evals.motor_flow

Turn 1 must give "Likely covered", cite P1 Clause 4.2 and the $650 excess.
Turn 2 asks for a claim draft and must produce an FNOL draft that is marked as a draft, not a submitted claim.
"""

from uuid import uuid4

from api.agent import build_agent, run_turn

TURNS = [
    "My car was hit in a car park. I found it parked with the rear bumper cracked.",
    "Yes, please draft the claim for me. It happened on 12 December 2026.",
]


def main():
    agent = build_agent()
    thread = f"motor-flow-{uuid4()}"
    checks = []
    for number, message in enumerate(TURNS, start=1):
        turn = run_turn(agent, "P1", message, thread_id=thread)
        print(f"\n===== Turn {number}\nCUSTOMER: {message}")
        for label, text in turn.steps:
            print(f"  {label}: {text[:300]}")
        print(f"CLAIMCHECK:\n{turn.reply}\n({turn.tokens} tokens, cost {turn.cost_usd})")
        if number == 1:
            checks += [("outcome is Likely covered", turn.outcome == "Likely covered"),
                       ("cites Clause 4.2", "Clause 4.2" in turn.reply),
                       ("states the $650 excess", "$650" in turn.reply),
                       ("searched the policy", "search_policy" in turn.tools),
                       ("looked up the excess", "get_excess" in turn.tools)]
        else:
            checks += [("made an FNOL draft", turn.fnol is not None),
                       ("draft is not submitted", bool(turn.fnol) and turn.fnol["status"].startswith("DRAFT")),
                       ("draft cites Clause 4.2", bool(turn.fnol) and "Clause 4.2" in turn.fnol["clause"])]
    print("\n===== Checks")
    for name, ok in checks:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}")
    print(f"\nMotor flow: {sum(ok for _, ok in checks)}/{len(checks)} checks passed")


if __name__ == "__main__":
    main()
