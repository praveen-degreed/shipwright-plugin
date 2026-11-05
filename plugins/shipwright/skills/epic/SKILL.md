---
name: epic
description: Deliver an epic in program mode: read its children from Jira, report which are ready and which are missing something, propose an order for the human to approve, then let the driver deliver the approved children as separate sessions. Use when the ticket is an epic.
---

# Epic (program mode)
You cannot run twenty children as nested helpers (a subagent cannot spawn subagents), so do not try.

1. `shipwright epic init KEY` reads the children and their blockers from Jira (read-only).
2. Read the epic and each child. Report, per child: ready to build, or what is missing (no design, an open product decision, a dependency on another team, no acceptance criteria, unclear repo). Flag decisions that belong to the product owner or design.
3. Propose an order (blockers first, independent children in parallel) and which children are in scope now. Hand it to the human at a `--kind plan` checkpoint. Only the human approves scope: `shipwright epic approve KEY --by NAME --include K1,K2`.
4. The driver delivers the approved children, each as its own chief session with its own worktree, plan checkpoint and draft PR: `shipwright-driver epic run KEY --parallel 2 --max-budget-usd N` (call it again to advance as children finish). `shipwright epic status KEY` is the board.
5. Report what shipped, what is blocked and why, and what was not verified.

Never approve an epic's scope or a child's plan yourself, and never merge or deploy. In a terminal session relay each child's checkpoint to the human (`shipwright-driver list` shows runs waiting) and pass their words on with `shipwright-driver answer RUN --by NAME --text "..."`.
