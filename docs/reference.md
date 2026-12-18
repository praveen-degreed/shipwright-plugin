# Shipwright reference

The detail behind the README: commands, hooks, state and layout. The flow itself is written once, in `plugins/shipwright/skills/ship/SKILL.md`; this page does not repeat it. `python3 plugins/shipwright/scripts/sw.py` prints the CLI's own usage.

## Commands
All commands are `shipwright ...` (the `bin/shipwright` wrapper runs `scripts/sw.py`; standard library only, Python 3.9+).

**Intake and investigation**
```
triage start KEY | --text FILE [--type Bug|Story] [--key KEY]   read a ticket (read-only, redacted) into ticket.md / ticket.json
triage brief KEY [--check]                    the ticket's discussion: decisions, questions and replies
triage check REPORT.json                      verify a triage report
resolve "QUESTION" --repo NAME [--terms a,b] [--ticket KEY]   look in the code, history, notes and ticket before asking (reads only)
checkout NAME | search TERM                   fetch origin/main in your clone and print how to read it through git (no folder)
lookup release|commit|history|suspects|before ...   history lookups
scout KEY | --ticket FILE                     a ranked first pass over your clones at origin/main (no model calls)
trace routes|find ...                         the hops a request takes across the repos
proposal check FILE                           the change-proposal checker (investigate)
capabilities [--match KEY|FILE] [--local]     the agents and skills each repo carries
review-skills                                 the repo's review skills
repos                                         where the Degreed repos are on this machine
```

**The question round**
```
ask open KEY                                  gather every open question into one batch and print it
ask answer KEY N --text "their words"         record an answer verbatim ("take the default" is an answer)
ask close KEY                                 close the batch (unattended: take the stated defaults)
ask show KEY                                  show the batch
ask person KEY --named N --account-id ID      record who a name written in the ticket text is in Jira (looked up read-only)
ask draft KEY --template | --file F           the question for the ticket's author as a comment to verify and review (tags the reporter by accountId); the CLI never posts it
ask posted KEY --comment-id ID                record the comment Claude posted after the person approved it
```

**Bug checklist**
```
step [start KEY --kind bug [--cause-only] [--reopen] | list | done N ... | verify ... | skip N | block N | unblock N | need N | probe | questions | facts | source-check | show]
```

**Breakdown (epic, or a story or task split into items)**
```
surface check FILE.json                       surfaces, work items, pr_strategy and open questions, citations verified
surface review KEY --verdict V --file REPORT  record the plan-reviewer's check of the split
surface question KEY --class C --question Q --default D --evidence E   a breakdown question (before the round only)
surface next KEY [--all]                      one ready item with its start commands
surface block KEY ITEM --class stuck|access-unrecoverable --reason T [--attempts T]
surface done KEY ITEM                         finish an item (refused unless its task passed, ran on the local stack, and every criterion passed or is allowed-unverified)
surface verify KEY --file REPORT --result verified --env STACK_URL | --result unverified --reason R   the whole-ticket check (a running local stack, or why it could not run)
```

**Task state (per worktree, enforced by the hooks)**
```
task init KEY --kind bug|feature [--route FILE] [--item W2] [--ui]
task show | approve | plan-review | surfaces | repro-test | gates [--start|--status|--tests CMD] | integrity
task criteria-check --ac N --result pass|fail|unverified --evidence F --env URL [--reason "needs-keys:|needs-deploy:|external-service:|needs-person-sign-in:|ENV: ..."]
task review | review-run | ux-review | design-check | figma | blast-radius | fix-round | route | tier | access | local-attempt
task default --question Q --chose C [--changes-scope] [--class C --evidence E]
task need-human --class C --question Q --default D --evidence E   (before the round; after it only stuck or access-unrecoverable)
task title-check | pr --title T --body-file F | pr-update --push | done | handoff --note T | --final
```

**Worktrees, stack, browser**
```
worktree new KEY --repo NAME [--item W2 --base BRANCH] | list | clean [--yes]
stack where|ls|status|main --ticket KEY|use [--name N]|release NAME|up|down NAME|rm NAME --yes
serve up|status|stop                          serve this worktree's branch with the repo's dev server
browser ready [--no-serve] [--json] | plan | check --host URL | login [--done]
design-compare --expected F --actual B        Figma values against computed values
```

**Other**
```
resume [KEY] [--json]       unfinished or cut-off work and how to continue
status [--json] [--all]     where the work stands (what the live mod shows), with each run's health first
health [--json]             each recent run: working, waiting on you, waiting on its work (what, since when), or stalled
outcome KEY                 whether the PR merged and whether anyone edited it after the last push
telemetry [KEY] [report]    each run in plain sentences: outcome, time, models, tokens, cost, errors, what got in the way, what waits on you
dashboard [--port N]        every run's metrics and blockers on one local page (read-only; act in the session, terminal or GitHub)
doctor [--json]             is this machine ready (never prints a secret)
playbook check|show         the repo's gates, experts and rules, each cited
pack check|status PACK.json a cited repo knowledge pack
knowledge check --dir DIR   check proposed knowledge notes
lesson add|list             short lessons from failures and corrections
profile add|list|use|remove|dev-env   saved test user and environment (never a secret)
conform [--base REF]        the branch's added lines against the repo's cited rules
route --kind K --text FILE  which steps a ticket needs
```

## Environment
`SHIPWRIGHT_HOME` (default `~/.shipwright`): tasks, triage, surfaces, investigations, lessons, profiles, proposed notes. `SHIPWRIGHT_REPOS_ROOT` (default `~/Degreed`), `SHIPWRIGHT_WORKTREE_ROOT` (default `<repos root>/worktrees`), `SHIPWRIGHT_STACK_ROOT` and `SHIPWRIGHT_STACK_HOME` for the local stack, `SHIPWRIGHT_USER` (default: git's user name). `SHIPWRIGHT_UNATTENDED=1`: `ask close` takes the defaults (set by the bench). `SHIPWRIGHT_LOCAL_ONLY`: no push and no PR.

## Hooks
`guard` (blocks merge, close, mark-ready, auto-merge, force pushes, pushes to a protected branch, secret reads, hand edits of Shipwright records; a convenience, not a security boundary), `scope` (edits stay inside the recorded scope and phase), `finish_gate` (the Stop hook: holds the session while work is left, lets it wait while the question batch is open in an interactive session), `session_start`, `prompt_hint`, `post_task`. If a task's `task.json` cannot be read, every hook says so instead of going quiet.

## State
Per ticket: `~/.shipwright/tasks/KEY/` (append-only `scratchpad.md`, `handoff.md`, `state.json`), `~/.shipwright/surfaces/KEY.json` and `KEY.progress.json` for a breakdown. Per worktree: `.shipwright/task.json` (with `task.json.bak` and a lock) and `.shipwright/evidence/`.

## Layout
```
plugins/shipwright/   skills/ agents/ hooks/ scripts/ checklists/ tools/local-stack/ bin/ knowledge/ playbooks/
tests/                the suite (code, hooks, wording locks, hygiene scan)
evals/                behaviour evals run headless on fixtures
bench/                the benchmark harness, and what its runs taught (bench/LEARNINGS.md)
docs/                 design, reference, local-stack setup, reasoning plan, research, archive/
managed-settings/     example managed settings for an organisation rollout
```

## Development
```
uv run pytest                              # the suite on the pinned environment
claude plugin validate plugins/shipwright
claude plugin test plugins/shipwright      # the live mod's own tests
```
CI runs the suite on Python 3.9 and 3.12. Stage new files before running it: the hygiene scan reads tracked files. To release: update `README.md`, `CHANGELOG.md` and `docs/design.md`, bump `version` in `.claude-plugin/marketplace.json` and `plugins/shipwright/.claude-plugin/plugin.json`, open a PR, merge it, then `claude plugin marketplace update degreed-harness` and `claude plugin update shipwright@degreed-harness`, and restart Claude Code.
