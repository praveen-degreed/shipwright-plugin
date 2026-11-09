# Plugin usage report (2026-11-10)

Source: the driver's own run records (`~/.shipwright-replays/*/runs/*/meta.json`) and the 7 run logs that kept raw output. Costs are what the driver reported (a leg's real cost is known when it ends). Only we have used the plugin so far, on tickets we chose.

## Totals
17 driver runs, **$39.55 reported**. Not included: the knowledge seeding run ($0.28), earlier replays and head-to-head runs outside the driver, and the interactive session itself.

## Runs
| Group | Runs | Cost | Outcome |
|---|---|---|---|
| Earlier investigations, Nov 5-6 (PD-137545 x3, PD-135615 x2, AIDATASCI-5417 x2, PD-133874, AIDATASCI-5418) | 9 | $25.5 | right cause and files each time; the recommended fix was wrong once (PD-137545); first runs cost up to $5.06, later $1.4-3.0 |
| Feature requests FEAT-1, FEAT-2 | 2 | $3.30 | verdict "partial" each; a silent-drop blocker found in SQL (confirmed) |
| PD-137744 investigations | 3 | $3.72 | one failed at $0.00 (slow rewound checkout); then $1.69 (cause right, missed the Python SourceLanguage change) and $2.03 (with the payload comparison: found it; still missed the QuizHelper line) |
| PD-137744 dry run, build to local PR checkpoint | 1 | $5.44 | same core change as the real PR; cost passed the $4 cap (per-leg cap, since fixed) |
| PD-136754, test of the stop gate | 1 | $1.58 | gate fired; run wrote 2 notes, one with a wrong quote that the checker caught |
| PD-135551 investigation | 1 | $3.42 | cause medium confidence; honest "not established" on how the call ended |
| PD-135551 plan and build (cap $4) | 1 | $3.32 | plan review caught 3 blocking issues; tests, gates, reviews passed; draft PR opened |
(PD-135551 totals $6.74 for investigation plus build.)

## What was used (7 logs)
`triage check` 14, `lookup release` 13, `task show` 13, `checkpoint` 11, `trace` 10, `proposal check` 8, `lesson` 8, `task surfaces` 8, `task triage` 7, `checkout` 5, `scout` 4, `task approve` / `repro-test` / `gates` 4 each, `task plan-review` 2, `blast-radius` 2, `knowledge check` 1. Agents: claim-verifier 5, test-author 3, implementer 3, rca 2, plan-reviewer 2, independent-reviewer 2, interrogator 2. Not exercised: reproducer, researcher, repo-mapper, the browser and API verifiers, ux-critic. Skill use is not visible in the logs.

## Cost trend and the live estimate
Cost per investigation fell from $5.06 to $1.4-2.0. The driver now shows an estimated running cost; replayed on 6 real runs it was within -19% to +22% of the actual cost.

## Not measured
Whether the knowledge notes, the payload comparison or the Ponytail rules change a result; any use by someone else; the benchmark.
