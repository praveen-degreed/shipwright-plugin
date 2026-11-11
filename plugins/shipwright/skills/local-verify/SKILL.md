---
name: local-verify
description: Verify a change end to end on a local full stack, reusing one that is already running, instead of waiting on a remote environment. Use when the repo playbook has a local_env entry and the change needs end-to-end verification.
---

# Local stack
Applies when `shipwright playbook show` has a `local_env` entry. The stack tool is the team's, found through `SHIPWRIGHT_LOCAL_STACK` (`shipwright stack where`); if it is not set, say so and ask the human for the folder, do not search for it.

- It uses the developer's own credentials, so **ask first, and never use a token or an `az` login without their say.**
- Tell them it uses the SHARED remote Dev or Staging database (read-only verification unless they allow writes), that cookies are per host (one browser session per stack), and that the work must be committed locally first (nothing pushed).
- **Reuse first.** `shipwright stack ls` lists the stacks. Most verification fits a stack that is already running: `shipwright stack use --approved-by NAME` switches its layer for this repo to the task's branch (it never forces over someone's uncommitted work), claims it for this ticket, and records its URL as the task's access. When the check is done, `shipwright stack release NAME`.
- **Only a second feature verified at the same time needs a second stack.** When `stack use` says no running stack is free (all claimed by another ticket, or none answering), run `shipwright stack up --approved-by NAME`. `shipwright stack status`, `down NAME` and `rm NAME --yes` manage stacks.
- Make the real request against the recorded URL and record each criterion with that URL: a local label is not evidence.
