---
name: blast-radius
description: Find what a change could break somewhere else, beyond the diff, and prove the one fact it is safe because of by running real code, not by writing it up. Use after the gates pass and before review, or for "what could this break".
---

# Blast radius

Adapted from PStack's `blast-radius` (MIT, see THIRD_PARTY_NOTICES.md). Listing callers is not the job: grep does that in a second. The
job is the breakage grep does not show. A writeup that sounds right proves nothing, so find the one or two facts the change's
safety depends on and prove them by running code.

## How sure are you
For each fact the change is safe because of, get as far down this list as is cheap and say where you stopped:
1 you said so (worthless alone) · 2 you pointed at a real `file:line` or the library's own source · 3 you walked the failure step by
step and showed the bad case cannot happen · 4 you ran it (a script or test calling the real code that fails loudly if you are wrong) ·
5 you reproduced it in the running app.

## Steps
1. **Read the change:** the diff, the symbols added, changed and deleted, and what behaves differently, including what the diff does not spell out.
2. **Find the one fact it is safe because of.** If it holds, most risky cases clear at once. Spend your time there, not on a long list of maybes.
3. **Run the repo's impact commands:** `shipwright playbook show --dir <worktree>` lists the `impact` entries (marked inferred when the repo does not document them and the tool may need installing; do not install anything unasked).
   **Look where grep stops.** Static tools give reachability: `nx affected --explain` (fe-workspace), `dotnet affected` (Degreed), the import
   graph and tests selected by the playbook (Python). They cannot see dependency injection, reflection, string-keyed routes, SQL objects,
   feature flags, or JSON and wire contracts between repos (.NET, coach-builder, assistant, frontend). Follow those by hand.
4. **Be honest about each risk:** a real chance and a real cost. Keep confirmed risks; list checked-and-cleared ones separately.
   Cite real `file:line`; a search that finds nothing is still an answer; never invent a caller or an API.
5. **Prove the one fact:** a script or test that runs the real code, run it, keep its output as evidence.
6. **Regression run:** run the affected tests the tools select plus the repo's gates, and record the real result.

## Write `.shipwright/blast-radius.md`
- What the change does (including the non-obvious part).
- **The one fact it is safe because of:** the claim, the how-sure level reached, and the proof (command and output); or `UNPROVEN`.
- **Risks:** how it breaks, `file:line`, likelihood and cost, how to check.
- **Cleared:** what you checked and why it is fine.
- **Before merge:** the cheapest test that would catch the real bug, including any script you wrote.
Then `shipwright task blast-radius --file .shipwright/blast-radius.md --level N [--unproven]`. An unproven safety fact goes to the
human at the hand-off; it is never hidden.
