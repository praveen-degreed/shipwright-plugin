---
name: drift-check
description: Compare the approved plan and acceptance criteria with the code that was written, and report only the differences. Also checks a repo knowledge pack against the code. Use after implementing and before review.
---

# Drift check

The goal is to find where the code diverged from, or failed to
implement, what the approved plan and criteria say.

1. **Inputs:** the approved plan, the numbered criteria (`shipwright task show`), the approved scope, and the diff
   (`git diff <base>...HEAD`). For a knowledge pack: the pack and the files it cites.
2. **Locate:** for each file, symbol, field, endpoint or behaviour the plan names, find it in the code (grep or the LSP). Read the current
   file, not memory.
3. **Detect:** report only differences, never what matches:
   - a planned feature, field, path or test that is absent;
   - an incomplete model (a field the plan specifies is missing);
   - a shortcut (a hard-coded value where the plan said dynamic);
   - architectural divergence (a different pattern or library than planned);
   - code the plan never mentioned (an unplanned file or behaviour: also drift, and a scope violation if outside the approved scope).
4. **Report** to `.shipwright/drift.md`: per plan section a bullet list of divergences, or "No drift detected". Be rigorous: a named
   object that is missing in the code is reportable.
5. Each divergence goes back to the implementer as a fix brief. Where the plan itself should change, the divergence goes back into the plan before more work (a corrected plan, reviewed again), or, when the code is the better choice and no criterion changes, it is a default recorded with `shipwright task default` and listed in the PR. Criteria change only with the person's answer from the question round.
