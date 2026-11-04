---
name: ship
description: Take a ticket or request to a reviewed draft PR the Degreed way: understand first, plan, work in an isolated worktree, pass the gates, get an independent review, verify in a browser when it is UI, and hand a draft PR to a human. Use when the user says ship, deliver, take this ticket end to end, or gives a ticket to implement.
---

# Ship (draft: the design is not approved yet)

This skill is a placeholder for the end-to-end workflow. Do not treat it as final. It exists so the plugin loads and the
guard hook is active while the design is written.

Rules that already hold:
- Work in a dedicated git worktree, never on `main`.
- Understand the problem from the code and history before changing anything; ask the human what the code cannot answer.
- Each repo's own `CLAUDE.md`, skills and reviewers win over anything here.
- Nothing is merged, deployed, or pushed to a protected branch. A PR is always a draft, opened only when the human says so.
- Answers and approvals are the human's own words; never record one on their behalf.

Tools: the `shipwright` command (investigation knowledge pack, gates, review of an existing branch, browser checks).
