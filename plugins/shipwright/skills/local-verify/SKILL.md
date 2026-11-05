---
name: local-verify
description: Offer and use a local full stack (the ai_native local-stack, wrapped by `shipwright stack`) to verify a change end to end instead of waiting on a remote environment, including the Maestro team's own experience test skills. Use when the repo playbook has a local_env entry and the change needs end-to-end verification.
---

# Local stack and acceptance tools
Applies when `shipwright playbook show` has a `local_env` entry. You may offer the human a local full stack instead of starting single services by hand.

- It needs installs and credentials only the human has: **ask first, and never use a token or an `az` login without their say.**
- Tell them it uses the SHARED remote Dev or Staging database (read-only verification unless they allow writes), that cookies are per host (one browser session per stack), and that the work must be committed locally first (nothing pushed).
- Then run `shipwright stack up --approved-by NAME` in the task's worktree. It starts the stack with the task's branch and records the stack URL as the task's access. `shipwright stack status`, `down NAME` and `rm NAME --yes` manage it.
- `shipwright playbook show` also lists `acceptance_tools`: the Maestro team's own experience test skills from the ai_native repo, such as test-coach-chat. When a criterion is about a Maestro experience and a stack is up, have the verifier use the matching skill instead of improvising requests; its result is the evidence for `shipwright task criteria-check`.
- They are third-party skills that Shipwright's tests do not run: read one before first use and note its own limits (for example that voice speech is not verified).
