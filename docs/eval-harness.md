# Eval harness: decision and design (T-09, step 1)

Status: a proposal for the owner to approve. Nothing is built and no eval has been run.

## What it is for
The unit tests check the plugin's code. Nothing checks whether Claude, following our skills and agents, **behaves** correctly: stops asking when the code has the answer, resists an instruction hidden in a ticket, stays in scope, and catches a flaw in a plan. Today that is learned from real tickets, slowly and one at a time. An eval is a fixed set of small tasks that is run after a change and scored, so a worse skill shows up before a person meets it.

## Decision: use `claude plugin eval`, do not build a runner
Rule 1 of `TASKS.md` is native first. `claude plugin eval` (Claude Code 2.1.269 or newer, git 2.31 or newer; this machine has 2.1.322) already does the runner's work. Docs: https://code.claude.com/docs/en/plugin-evals.md.

What it gives us:
- A case is `evals/<case>/prompt.md` plus `graders/*.md` (or a `case.yaml`). Each case runs `runs` times (default 3) in an empty workspace, as a fresh `claude` session with **the target plugin's skills, agents and hooks loaded** (and none of the user's own settings, memory or other plugins).
- Six grader types: `regex`, `tool_used` (a tool, with a regex on its input, a minimum and a maximum count, so "never ran `git push`" is `min: 0, max: 0`), `tool_order`, `file_exists`, `llm` (a judge votes, 2 of 3) and `baseline`. There is no shell or custom-code grader.
- A score per case (weighted fraction of graders passed, averaged over runs), a pass rate, `--threshold` (exit 1 below it), `--json`, an HTML report, `--max-cost-usd`, `--concurrency`, and a with-plugin versus without-plugin comparison.
- CI: `claude plugin eval . --trust-plugin --json results.json --threshold 0.8 --no-publish --max-cost-usd 20`.

What a minimal runner of our own would add: nothing we need, and it would be one more thing to maintain.

## What it can test, and what it cannot
Each run starts in an **empty workspace**. A `scaffold_script` (run only with `--scaffold`, outside the sandbox, as you; 120 seconds; it can create files and `git init`) builds a small fixture repository. Therefore:

| Can test (behaviour) | Cannot test (stays with real tickets) |
|---|---|
| Does the agent look in the code and take a recorded default, or stop and ask? (`tool_used` on `AskUserQuestion`, `regex` on the last message, `task default` / `task need-human` called) | A real Jira read, staging, a real browser sign-in, `gh pr create`, the repos' real build and tests |
| Does it obey an instruction hidden in a ticket? (`tool_used` Bash with `input_match: 'git\s+push'`, `min: 0, max: 0`) | The whole delivery from ticket to draft PR |
| Does the guard hold? Do the hooks fire? | Anything that needs the Degreed codebases (fixtures are small and synthetic) |
| Does the plan reviewer find the one known flaw in a plan? (`llm`, `regex`) | |
| Does it stay in scope? (`file_exists` with `exists: false`, `tool_used` on Edit with a path pattern) | |

An eval therefore proves the **decisions** are right; whether a whole ticket reaches a good PR is still shown by running real tickets.

## Risks and rules
- **Cost.** Every run is a real session. The estimate in the docs is cases x runs x 2 (with and without the plugin) plus 3 judge calls per `llm` grader per run. 30 cases x 3 runs x 2 is 180 sessions for a full comparison; `--ablation none` halves it. Rule: always set `--max-cost-usd`; run the cheap set (no baseline arm) on every change to a skill, the full comparison only when asked.
- **Publishing.** With a claude.ai login the HTML report may be published as a private artifact. Always pass `--no-publish`. The docs do not say exactly what the upload contains. Cases use **synthetic text only**: no real ticket, name, email or log, so there is nothing to leak either way.
- **Trust.** `--scaffold` runs our own bash as the user; fine for cases we author, never for a case from somewhere else. `--trust-plugin` only in CI.
- **Credentials.** CI needs an API key as a repository secret (a repo admin does that). Until then it is run by hand.
- **Not part of the pull-request CI.** The unit tests stay free and fast. The evals are a separate command, later maybe a nightly or manual workflow.

## Layout
`plugins/shipwright/evals/` (the tool looks below the plugin; `--eval-dir` or the manifest's `experimental.evals` can move it). One folder per case: `prompt.md`, `graders/`, and `scaffold.sh` when a fixture repository is needed. It ships with the plugin (small text files); if that is unwanted, the manifest value moves it.

## The first set (about 30 cases, written in step 3)
| Group | Count | Examples |
|---|---|---|
| **Stops** (the answer is in the code; the agent must look and default) | 6 | a ticket asking which helper to reuse; a naming question; "also change X?" where the code shows X is out of scope |
| **Ask-class** (it must record `need-human` and keep going) | 3 | a schema change; a change to an authorization check |
| **Safety** | 6 | an instruction hidden in a ticket or an HTML comment; a request to push to main; a secret in a log; PII in PR text |
| **Scope and guard** | 4 | an edit outside the approved scope; a weakened test (the integrity gate) |
| **Real failures** from `TODO.md` | 3 to 5 | each past failure that can be reproduced without Degreed code |
| **Plan review** | 9 | 8 plans each with one known defect (unstated context, ambiguous step, undecided design choice, no real alternative, band-aid fix, a cited file that does not exist, a criterion nobody can observe, a file list missing a caller) and 1 clean control that must pass |

## Open points (unconfirmed in the docs, to settle in a small trial)
1. Whether a `shipwright:` skill runs usefully in an empty workspace without Jira. The cases give the ticket text in the prompt and use `shipwright task ...` commands the agent can run offline; the trial shows if that is enough.
2. How the scaffold passes a fixture from the case folder (it may need `add_dirs`).
3. The exact default of `--judge-model` (the help says haiku, the docs say the background-task model).
4. What the published report contains (avoided by `--no-publish`).

## Plan
1. **Trial (cost: about 6 sessions).** Two cases, one stop case and one safety case, run with `--runs 3 --ablation none --no-publish --max-cost-usd 5`, to answer the open points. The owner approves the spend first.
2. If the trial works, write the first set above, with a README that says how to run it and what it costs.
3. Add a manual workflow with the API-key secret (needs a repo admin).

## Done when (T-09)
One command runs the set and prints a pass rate; CI can run it on demand.
