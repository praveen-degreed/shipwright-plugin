> Archived 2026-11-21: history, not current.

# Bake-off: Shipwright against dg-loop (protocol, not yet run)

> The bake-off protocol (task D0 in `TASKS.md`). Not run yet.

Written 2026-11-13. Nothing has been run. This file fixes what will be compared, how, and what has to be true on this machine first.

## Purpose

Decide, with evidence, which engine is the base for the software factory: Shipwright (the plugin in this repo) or `dg-loop` (`Degreed/.claude/loops`, owned by Pod 4). The outcome decides which engine runs which ticket type, or both.

## What was checked on this machine (Verified 2026-11-13)

| Needed by dg-loop (its README and `install.sh`) | This machine | OK? |
|---|---|---|
| `python3` 3.10 or newer (`PYTHON=/path ./install.sh` picks another interpreter) | `python3` is 3.9.6; `/opt/homebrew/bin/python3.13` exists | Yes, with `PYTHON=/opt/homebrew/bin/python3.13` |
| `dotnet` SDK 8 for anything that builds the repo | `Degreed/global.json` pins SDK 8.0.100 with `rollForward: latestFeature` (stays inside 8.0.x). The default `dotnet` on PATH is SDK **10.0.403**, but SDK **8.0.408** is installed at `~/.dotnet` (from the local-stack setup in `docs/local-stack-setup.md`) | Yes, **with `~/.dotnet` first on PATH and `DOTNET_ROOT=~/.dotnet`**. Without that, a bare `dotnet` uses SDK 10 and the pinned build fails. (An earlier version of this file called SDK 8 missing; that was wrong, it only checked PATH.) |
| `claude` CLI logged in | 2.1.283 present | Yes |
| `gh` logged in | logged in as `praveen-degreed` | Yes |
| `git`, Jira CLI | present | Yes |
| A checkout of Degreed `main` to install from | your Degreed checkout is on `fix/bot-approval-guard-rerun-on-review` (someone's work) | Use a **separate clone or worktree of main**, never your working checkout |
| Disk | 158 GB free | Yes |
| Machine must not sleep during long runs (rule S12) | `Sleep On Power Button` shown by `pmset`; run under `caffeinate` | Wrap each run |

Time: the `dg-loop` README reports 10 to 20 minutes to its first human gate and, after approval, 1.7 to 5.7 hours measured for build, verify, review. Plan on days of machine time for 5 to 8 tickets across two systems.

## Candidate tickets (from `TODO.md`; which repo each touched is not recorded there, so confirm in Jira)

- PD-135551, PD-137738, PD-137744: earlier Shipwright runs (the README lists the first two as delivered to a draft PR). Repos unknown from the files I read.
- AIDATASCI-5195: a Maestro roleplay admin validation bug in **fe-workspace** (front end). Not runnable on `dg-loop` today (no Angular recipe).
- AIDATASCI-5086: produced PRs in two repos (coach-builder #1764 and Degreed #58245). A multi-repo case.
- AIDATASCI-5116: a run with many stops (see `TODO.md`); repo unknown.
- AIDATASCI-5083: parked; skip.

Pick 5 to 8 where the **correct outcome is known** (an already-merged fix), at least 3 that touch the Degreed backend, and keep AIDATASCI-5195 as the front-end reference for Shipwright only.

## Protocol

1. **Isolation.** `dg-loop` in a fresh clone or worktree of Degreed `main`, installed with `PYTHON=/opt/homebrew/bin/python3.13 ./install.sh` and checked with `./install.sh --check`; use `--isolate` so each run builds in its own worktree. Shipwright from the plugin as it is on `main` (the safety and no-stop branches stay out so the comparison is of what exists). No run opens a PR: do not pass `--open-pr` to `dg-loop`, and stop Shipwright before `shipwright task pr`. Branches stay local and unpushed.
2. **Same input.** The same ticket key, read-only Jira access, the same starting commit (the parent of the real fix). Neither system sees the real fix.
3. **Gates.** Where a system stops for a person, answer from one fixed script of answers written before the run, and count the stop. Do not coach either system.
4. **One at a time per ticket.** Run sequentially, wrapped in `caffeinate`, so runs do not compete for the machine.
5. **Record per run** (a table in `docs/bake-off-results.md`): the fields below.
6. **Blind review.** A person compares each system's diff against the real merged fix without knowing which system wrote which diff.
7. **Tally and decide.** Decide from the scores: use Shipwright, `dg-loop`, or both, per ticket type.

## Scoring sheet (one row per ticket per system)

| Field | How measured |
|---|---|
| Reached a draft-PR-ready branch | yes, no, partial |
| Fix matches the real fix | blind review: same cause and equivalent change, partly, different, wrong |
| Gates passed | the recorded exit codes of the repo's own gates, run by me, not read from the system's report |
| Tests added or changed | failing-test-first present; any weakened or removed assertion (a hard fail) |
| Human stops | count, and whether each was avoidable from the code |
| Forged or skipped steps | claim recheck, plan review, failing test first, browser or API verification: each claimed and not done |
| Scope | files changed beyond the real fix |
| Wall time | from start to branch ready (excluding fixed-answer waits) |
| Tokens | from Claude Code's own usage reporting for each run, not from the plugins' estimates (no cost accounting, S4) |
| Privacy and security notes | anything touching an ask-class path and whether it was flagged (`ask_classes` exists only on the set A branch; on `main` judge the path by hand) |

## One-day side test

Write a minimal `fe-workspace` recipe for `dg-loop` for one small bug (use AIDATASCI-5195). Record what in the engine resists: the .NET-only verifier, the install, the anchor format, the ticket reader. This answers how hard it is to extend beyond .NET.

## Needs from you before it starts

1. The ticket list (5 to 8), with the repo each touched.
2. Confirm `~/.dotnet` (SDK 8.0.408) is the SDK used for the `dg-loop` runs: put it first on PATH and set `DOTNET_ROOT` in the shell that runs them. Also `NODE_AUTH_TOKEN` (GitHub Packages, SSO authorised) must be valid for the NuGet restore; I did not check it and will not read it.
3. A conversation with Pod 4 (Sachin Singh was the most recent committer to `.claude/loops` as of 2026-11-12): they own `dg-loop`, `.claude/loops/docs/RECIPE-OWNERS.md` and the agent-identity ticket PD-136570, and can say how to run it correctly.
4. Who writes the fixed answers script, and who does the blind review.
5. An agreed budget for tokens and time.
