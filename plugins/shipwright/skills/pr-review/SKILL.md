---
name: pr-review
description: Shared last step of the bug and feature workflows: open the draft PR, review it with the repo's own review skills as they are on main, fix the valid findings, push, and stop at the PR. Use after the change is built and verified.
---

# Draft PR and the repo's review

1. **Open the draft PR** once the gates and the local check pass (a UI criterion that cannot be checked in a browser because no signed-in session exists, as in a headless run, is recorded `shipwright task criteria-check --ac N --result unverified --reason "no signed-in browser session"`; it does not block the PR and is listed under "Not verified"): `shipwright task pr --title "KEY: ..."`. It pushes the branch and opens a draft; the title starts with the ticket key and follows the repo's PR template. The body carries what changed, how it was verified, the assumptions made, and what was not verified (a bug adds the cause and the reproduction; a feature adds the design or plan summary and the decision log).
2. **Review it as the repo does.** The repo's review skills are in this worktree, which was cut from main, so they are main's versions: `repo_review_skills` in `shipwright task show` lists them (`shipwright review-skills`), for example `dg-pr-review` in Degreed, `fe-review` in fe-workspace, and for a Maestro change the Maestro-specific ones (`dg-maestro-review`, `maestro-reviewer`). Run them in analysis-only mode: print the findings, post nothing to the PR. `interrogator` runs only when `shipwright task show` lists it for this route.
3. **Fix the valid findings.** Check each finding against the code before acting on it, and drop the ones that do not hold. Commit, push to the same branch, and run the review once more.
4. **Record it.** `shipwright task review --verdict findings_addressed|pass --file <review notes> --repo-review NAME`, then `shipwright task pr-update --push` to refresh the evidence in the PR.
5. **Stop** with the PR link, what was verified, and what was not. Marking it ready and merging stay with the person; never merge, deploy, or push to a protected branch.
6. **Afterwards,** once the PR is merged or closed, `shipwright worktree clean` shows the finished worktrees (merged or closed and pushed, no uncommitted changes) and `--yes` removes them and their local branches.
