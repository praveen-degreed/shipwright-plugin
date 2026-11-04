# Shipwright plugin: design (v0.1 draft, for approval)

## Goal
Use Claude Code as normal, with a harness around it that takes a ticket or request to a **reviewed draft PR with
evidence**. The model does the thinking; hooks and code do the enforcing. Nothing is merged, deployed or pushed to a
protected branch, and a PR is a draft a human opens.

## Principles
1. **Layer, don't replace.** Each repo's own `CLAUDE.md`, skills, agents and reviewers win. The plugin discovers and calls them.
2. **Rules live in hooks and code, not prompts.** A prompt can be ignored; a blocking hook cannot (when force-enabled).
3. **Humans decide the human things:** criteria, risky changes, answers, the PR. Their words are recorded, never written for them.
4. **Verify before done.** A session in ship mode cannot finish until gates, review and (for UI) browser checks pass on the current commit.

## Parts
| Part | What it is | Status |
|---|---|---|
| Guard hook (PreToolUse) | Blocks secrets, force-push, protected-branch push, merge/approve, publish, destructive deletes | **built, tested live** |
| Scope hook (PreToolUse) | Edits outside the approved plan's files ask first; `.git`, migrations, auth paths follow the repo's escalate list | to build |
| Finish gate (Stop) | In ship mode, blocks finishing until `shipwright gate-check` passes (clean tree, gates green on HEAD, review bound to HEAD, browser check if UI). Max 3 re-entries, then stops and says what is missing | to build |
| Context hook (SessionStart) | Tells the session which repo, task, worktree, plan and criteria are active | to build |
| `ship` skill + `ship-*` skills | The workflow below, one skill per phase so context stays small | placeholder |
| Subagents | `investigator` (read-only, cited), `independent-reviewer` (read-only, fresh context, evidence required) | to build |
| `shipwright` CLI (engine repo) | `learn` (knowledge pack), `gate-check`, `verify`, `review-branch`, `browser-check`, `pr`, policy, budgets, evidence | mostly built; `gate-check`, `verify`, `pr` to add |

## Workflow (checkpoints in bold)
1. **Intake.** Ticket (Atlassian MCP), Figma and screenshots (MCP/images), PRD (Confluence). Claude Code reads images natively.
2. **Understand.** Load the repo's knowledge pack; `investigator` writes a cited report; ask the human what code cannot answer. **Human answers.**
3. **Plan + criteria.** Plan, alternatives, risks, test plan. **Human approves the criteria in their own words.** Policy check on the files.
4. **Worktree.** One per task, from the repo's base commit. Install without credentials where possible.
5. **Implement** with the repo's own experts (`angular-expert`, `py-*`, repo skills). Reproduce a bug with a failing test first.
6. **Verify.** `shipwright verify`: the repo's real commands (targeted Jest/pytest/dotnet test), diff gates (no suppressions, skips, secrets), regression vs base.
7. **Independent review.** Fresh-context reviewer plus the repo's reviewers, run side by side; blocking findings need evidence; bounded repair loop.
8. **Browser verification** for UI: the repo's `browser-verify`, or `shipwright browser-check`. Human-logged-in session only.
9. **Evidence + draft PR.** `shipwright pr`: repo conventions (Jira key in title, commit scope), evidence, open gaps listed. **Opened only on the human's go-ahead.**
10. **Learn.** Outcome and cost logged; nothing changes policy without a human.

## Layering on the repos (by calling, not copying)
| Repo | Review | Tests | Browser | Note |
|---|---|---|---|---|
| fe-workspace | `fe-review`, `maestro-reviewer` | `dgx-test-runner` | `browser-verify` | follow its lifecycle and Jest-config rule |
| Degreed (.NET) | `dg-wip-review`, `dg-pr-review` | `dotnet test` on the `*.Unit` project; no `dg.ps1` on macOS | Cypress skills | SQL, auth, tenancy, NuGet: always human approval |
| degreed-coach-builder | `review-prs-be` (`py-*`), run non-interactively, print only | `PYTHONPATH=backend pytest` | n/a | no unit tests in CI today |
| degreed-assistant | independent reviewer only | `pytest tests/` + `ruff` | n/a | thin repo; org skills matter most |

## Enforcement tiers
- **Personal plugin:** hooks run but a user can disable them.
- **Managed settings (recommended for the team):** force-enable the plugin and its hooks so the guard and finish gate cannot be switched off.

## Build order (each ends with a real check, not just unit tests)
1. Guard hook, tested live. **Done.**
2. Engine: `gate-check`, `verify`, `pr`. Then the Finish gate and Scope hook, tested in a live session.
3. Skills and subagents; the independent reviewer evaluated with `claude plugin eval`.
4. Repo layering: discovery in `shipwright learn`, review fan-out per repo.
5. Managed-settings pack and the install guide.
6. One real ticket per repo end to end, scored with `shipwright scorecard`.

## Risks
- Plugin hooks run with the user's rights and are not sandboxed; only managed settings make them non-bypassable.
- Model behaviour (does it follow the skills?) cannot be unit tested; it needs evals and real runs.
- Some features are Claude Code version-gated; pin a minimum version.
- Every skill adds context; keep skills short and split by phase.

## Not in scope
Merging, deploying, production data, a shared multi-user control plane, a bundled MCP server list (use the ones you have).

## Decisions needed
1. **Commit attribution:** keep the `Co-Authored-By` trailer and PR footer (recommended: honest and auditable), or use the team marketplace's "AI initiated:" format?
2. **Enforcement:** personal plugin first, then managed settings for the team?
3. **Engine location:** keep the engine in `praveen-degreed/shipwright` and have the plugin call it (recommended), or fold it into this repo?
