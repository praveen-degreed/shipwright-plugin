# Audit: Shipwright skills, agents, knowledge and playbooks against "Software factories compared"

Date: 2026-11-18. Read only. Nothing was changed.

Sources:
- Report: `docs/research/reports/Software factories compared.md` (cited as `R:line`).
- Needs: `docs/research/research_notes/Software factories compared/our_needs.md` (cited as `N:line`).
- Plugin root: `plugins/shipwright/` (paths below are relative to it unless they start with `docs/`, `README.md` or `TODO.md`, which are relative to the worktree root).

Report anchors used in the tables:
- Gates G1–G9: `R:143-155`. Optional steps: `R:159-170`. Phase 1 data points P1–P10: `R:114-129`. Ranked gaps 1–8: `R:89-102`. Fit table: `R:68-87`. "What not to build": `R:176-178`.

Verdict words: KEEP, KEEP but trim, MERGE into X, REPLACE with the repo's own Y, DROP.

---

## 1. Skills (`skills/*/`)

| Part | What it does today | Research verdict | Fit with our repos | Verdict | Maps to |
|---|---|---|---|---|---|
| `ship` | Entry point. Runs `resume`, picks investigate / bug / feature, then tells the session to "become the chief" and follow `chief.md` (`skills/ship/SKILL.md:8-20`). Holds the "resolve, don't ask" rule and the ask-class exception in one 600-word line (`:19`). | Supported: a small fixed frame, agent fills it (`R:7-17`); humans at start and PR only (`R:52-56`). | No repo has a cross-repo entry. Degreed `dg-jira-to-pr` and `dg-loop` cover .NET only (`N:87-92`). | KEEP but trim. Move rules that `chief.md` repeats to one place. | Router into Phase 1 / Phase 2 |
| `bug` | One 15-item checklist held by `shipwright step`; each item closes on CLI-checked evidence (`skills/bug/SKILL.md:8-27`; items in `checklists/bug.json`). | Partly supported. Outcome items (3, 10–14) match G2–G9. Process items 4, 5, 7, 8 are gated as hard items; the report says gate outcomes only (`R:17`, `R:161`). Same 15 items for every bug is gap 4 (`R:98`). | Fits; no repo has a bug checklist. | KEEP but trim: keep G1–G9 as fixed items, make items 4, 5, 7, 8 optional by rule. | G1–G9, optional steps |
| `feature` | 10-step feature flow: understand, exists, challenge, design, plan + review, worktree, test-first, verify, try to break it, PR (`skills/feature/SKILL.md:14-23`). | Supported in shape (Phase 1 then Phase 2, `R:106-112`). Step 9 always runs an adversarial pass (`:22`); the report says do not stack reviewers (`R:178`). | Fits. fe-workspace `pm-expert` can sharpen fuzzy requirements (playbook `fe-workspace.json` experts). | KEEP but trim: step 9 becomes a triggered optional step. | P1–P10, G3–G9 |
| `triage` | How-to for bug items 1–8: reproduce where the ticket says, read main through git, Datadog search, past decisions, model bugs, recheck (`skills/triage/SKILL.md:6-49`). | Supported as the owner of "Minimise and history" (`R:165`). Item 4a Datadog has no report gate (see section f). | Uses Degreed `dg-datadog` for conventions (`:32`); fits. | KEEP but trim (1884 words, the largest skill). | Optional step "Minimise and history"; P3 |
| `claim-verify` | Fresh-context recheck of every triage claim; a bug cannot finish without it (`skills/claim-verify/SKILL.md:8-22`). | Supported only as an optional step: "Cause recheck in a fresh context" when the test is not symptom-level, the fix spans repos, or G7 fires (`R:166`). Report lists it under "do not stack reviewers" (`R:178`). | No repo equal. | KEEP but trim: make it triggered, not mandatory (today mandatory, `checklists/bug.json:71-72`). | Optional step "Cause recheck" |
| `surface-map` | Writes the surfaces / work items / open questions JSON; `surface check` verifies cites (`skills/surface-map/SKILL.md:10-31`). Each answer from code gets a fresh-context falsify pass (`:19`). | Supported: named as the P4 check (`R:124`). The per-answer falsify subagent has no evidence and adds cost. | No repo equal. fe `component-pattern-analysis` and `apollo-expert` PLAN mode feed P5 (`R:125`). | KEEP but trim: drop the per-answer falsify subagent; merge schema with `change-proposal.md`. | P4, P5, P10 |
| `plan` + `standards.md` | Plan with Alternatives / Zero-Decision / zoom-out, `Repo experts:` line, plan review limit (`skills/plan/SKILL.md:8-27`; `standards.md:1-30`). | Supported for features (`R:131`). For bugs it contradicts the bug flow (section c). Plan file is Markdown; the report wants `plan.json` made by the CLI (`R:131`). | `Repo experts:` line matches P9 and fe `lifecycle.md` delegation (`N:30`). | KEEP but trim: remove bug inputs (`:10`, `:15`); fix duplicate step "3a" (`:17`, `:20`). | P6, P9, P10 |
| `implement` | Worktree, failing test first, repo experts, gates, e2e, blast radius, PR (`skills/implement/SKILL.md:10-19`). | No evidence for a separate skill. It repeats `feature` steps 6–10 and `chief.md:41-53`. | Names fe `angular-expert` first (`:13`); fits. | MERGE into `feature` Phase 2 (and the chief brief rules). | G3–G5 |
| `drift-check` | Compares the diff with the plan and criteria; reports only differences (`skills/drift-check/SKILL.md:11-24`). | Supported: "a drift check compares the diff with P4 and P6 before review" (`R:112`, `R:135`). | No repo equal. | KEEP | Phase 2 control (before G6) |
| `blast-radius` | Finds the one safety fact and proves it by running code (`skills/blast-radius/SKILL.md:8-37`). Runs on every bug and feature (`agents/chief.md:47`, `skills/bug/SKILL.md:10`). | Supported only as triggered: shared lib, DTO, `data-dgat`, Foundation, cross-repo (`R:169`). | `py-contract-checker` via `review-prs-be` covers cross-repo contracts for Python (`N:126`). | KEEP but trim: trigger by path globs, not always. | Optional step "Blast radius" |
| `local-verify` | Reuse or start the local stack; machine check table; record a stack attempt (`skills/local-verify/SKILL.md:7-30`). | Partly supported: the machine check is P7 "prerequisites proven now" (`R:127`). Report: local stack is slow (341 s) and combined-stack verify is not built (`R:84`). | Degreed has PR envs and `dg-pr-test` (`N:96`); fits as a fallback. | KEEP but trim: move the machine check into a P7 probe. | P7, G4 fallback |
| `browser-verify` | One command `shipwright browser ready`, `ENV:` handling, origin rules, agent-browser evidence (`skills/browser-verify/SKILL.md:10-51`). | Supported as optional "Browser verification" and as the G2/G4 UI fallback class (`R:157`, `R:167`). | Report names fe `browser-verify` agent and `browser-session` as owner (`R:167`). `browser-session` needs a person to name a 1Password item (`N:47`), which conflicts with "never in chat". Shipwright's vault path avoids that. | KEEP. Call the fe `browser-verify` agent where its sign-in works; keep this as the fallback. | Optional step "Browser verification"; G2/G4 fallback |
| `figma-verify` | Records Figma link, runs `design-verifier`, loops to zero mismatches (`skills/figma-verify/SKILL.md:11-15`). | Supported as optional "Design and privacy checks" when a Figma link exists (`R:170`). | fe `browser-verify` agent "can compare against Figma" (playbook `fe-workspace.json` `browser_verify`). | KEEP but trim (remove the "agree tolerance with the human" stop, `:12`). | Optional step "Design" |
| `pr-review` | Opens the draft PR in the repo template, runs the repo's review skills from main, fixes, records (`skills/pr-review/SKILL.md:8-18`). | Supported: G6 second half and G8 (`R:152-154`); "reuse `fe-review`, `dg-pr-review`, `dg-maestro-review`, `cb-pr-review`" (`R:79`). | Exactly the reuse the report wants. | KEEP | G6, G8 |
| `investigate` + `change-proposal.md` | Read-only feature/task investigation ending in a JSON change proposal (`skills/investigate/SKILL.md:8-45`; `change-proposal.md:5-28`). Holds the `observability:` lane rule (`:24`). | Supported: it is Phase 1 for a feature as a product (Factory Spec Mode, `R:110`). The proposal already holds P2 (`existing_prs`), P3 (`available`), P4 (`surfaces`), P10 (`open_questions`). | Degreed `dg-jira-investigate`, `dg-integrations-investigate` exist (`N:93`); the skill already defers to repo skills (`:23`). | KEEP but trim; MERGE its schema with `surface-map` into one Phase 1 data-points file. | P1–P5, P10 |
| `learn` | Turns merged fixes into candidate knowledge notes (`skills/learn/SKILL.md:9-33`); user-invoked only (`:4`). | No evidence. Off the run path. | No repo equal. | KEEP (costs nothing on a run). | none |
| `setup` | One-time machine check and safe fixes (`skills/setup/SKILL.md:8-19`). | No evidence for a skill; P7 needs the same probes per run (`R:127`). | No repo equal. | KEEP; reuse its probes in P7. | P7 (partial) |

## 2. Agents (`agents/*.md`)

| Part | What it does today | Research verdict | Fit with our repos | Verdict | Maps to |
|---|---|---|---|---|---|
| `chief` | Coordinator: routes, dispatches, verifies, fix rounds, hand-off; holds 22 Datadog read tools (`agents/chief.md:4`, `:10-58`). 2192 words. | Supported as the Phase 2 orchestrator. Contradicted on one point: the report wants the CLI to start the reviewer headless so "the chief never relays it" (`R:152`, `R:174`); today the chief spawns and reads it (`:48`). | dg-loop is its own orchestrator for .NET (`N:87`); bake-off not run (`R:178`). | KEEP but trim: drop text that repeats `ship`, `bug`, `plan`; fix conflicts (section c). | Phase 2 frame |
| `implementer` | Generic writer for one brief (`agents/implementer.md:9-28`). | No direct evidence; report wants repo agents named per item (P9, `R:128`). | Repo agents lead (`skills/plan/SKILL.md:24`). | KEEP but trim: fallback for config/docs only; MERGE `test-author` into it. | G3–G5 fallback |
| `test-author` | Writes the failing test / acceptance tests (`agents/test-author.md:11-24`). | Supported in purpose (repro test is the best lever, `R:25`); a separate agent has no evidence. The plan already gives tests to the repo expert (`agents/chief.md:41`). | fe `angular-expert` writes specs (`N:51`); fe `dgx-test-runner` picks the Jest config (`N:42`). | MERGE into `implementer` (one fallback writer). | G3 |
| `angular-nx-expert` | Angular 22 / Nx writer, "fallback when the repo has no agent" (`agents/angular-nx-expert.md:3`). | No evidence for a copy; "do not copy repo rules into the plugin" (`R:178`). | The only Angular repo is fe-workspace, which has `angular-expert` and `apollo-expert` (`N:51`). Lines 19-26 copy fe standards. | REPLACE with the repo's own `angular-expert` (+ `apollo-expert`). | P9 |
| `dotnet-expert` | .NET writer, fallback; `dg-backend-change` leads when named (`agents/dotnet-expert.md:3`). | No evidence for a copy (`R:178`). | Degreed has skills (`dg-backend-change` etc.) but no writer agent (`N:91`). | KEEP but trim: drop the copied rules (`:19-26`), keep grounding steps. | P9 |
| `fastapi-expert` | Python writer, fallback; `cb-*` lead (`agents/fastapi-expert.md:3`). Says "single-line `//` comment" for Python (`:15`). | No evidence for a copy (`R:178`). | coach-builder and assistant have no writer agent (`N:125`, `N:146`). | KEEP but trim; fix `//` to `#`. | P9 |
| `llm-expert` | Prompt / guardrail / agent work; replay on base first, 15+ runs (`agents/llm-expert.md:16`, `:25-29`). | Supported: optional "Real-model evaluation" (`R:168`); P3 LLM replay with `repeat` ≥ 3 (`R:122`); PD-138018 lesson (`R:58`). | Reuses `pytest_llm_eval`, promptfoo (`:26`); fits. | KEEP | P3 (LLM), optional step |
| `independent-reviewer` | Fresh reviewer of diff vs criteria, confidence ≥ 70 acted on (`agents/independent-reviewer.md:10-32`). | Supported: G6 "a read-only reviewer, no shared context" (`R:152`); METR merge gap (`R:27`). Report adds i18n, `data-dgat`, STE checks (`R:152`); the agent has none of them. | Then the repo review runs (`skills/pr-review/SKILL.md:10`). | KEEP but trim; add the i18n / `data-dgat` / STE checks; run it headless from the CLI. | G6 |
| `interrogator` | Adversarial pass, keeps only findings proven by a run (`agents/interrogator.md:10-26`). | Contradicted as a default: "do not stack reviewers" names it (`R:178`). | `review-prs-be` already has an adversarial pass and judge (skill list). | MERGE its "prove it with a run" rule into `independent-reviewer`; DROP the agent. | none (G6) |
| `plan-reviewer` | Fresh check of the plan: context, Zero-Decision, Alternatives, facts (`agents/plan-reviewer.md:13-28`). | Supported: "the `plan-reviewer` agent checks the plan in a fresh context" (`R:131`); fit table row (`R:81`). | No repo equal. | KEEP (features, epics, multi-repo only). | P1–P10 check |
| `acceptance-verifier` | Browser check of each criterion with screenshots (`agents/acceptance-verifier.md:10-38`). | Supported as the fallback owner of "Browser verification" (`R:167`). | fe `browser-verify` agent is the first owner (`R:167`); `maestro-qa-plugin` UI testers exist for Maestro (`N:126`). | KEEP but trim (fallback to fe `browser-verify`). | Optional step; G4 UI fallback |
| `api-verifier` | Real requests on the local service per criterion (`agents/api-verifier.md:10-30`). | Supported by "proof by execution" (`R:21`); no named gate. | Degreed `dg-pr-test` runs on PR envs (`N:96`); `maestro-qa-plugin` API testers for Maestro. | KEEP | G4 (backend evidence) |
| `design-verifier` | Figma vs computed style within tolerance (`agents/design-verifier.md:10-25`). | Supported only as the optional design check (`R:170`). | No repo agent measures numbers. | KEEP (triggered by a Figma link only). | Optional step "Design" |
| `ux-critic` | UX review of a running UI (`agents/ux-critic.md:10-31`). | Contradicted as a default: named in "do not stack reviewers" (`R:178`). Not in the optional-step list (`R:163-170`). | fe `fe-review` checks a11y and Apollo; `agent-browser a11y` gives axe data (`skills/browser-verify/SKILL.md:40`). | DROP; fold the `a11y` and states checks into acceptance verification. | none |
| `repo-mapper` | Cited knowledge pack per area; "layer ask" JSON mode for investigate (`agents/repo-mapper.md:13-37`). | Partly supported: layer ask feeds P4 cross-repo (`R:124`). Pack mode: no evidence. | fe `kb/` already maps features (`N:53`). | KEEP but trim: keep layer ask; drop pack mode unless used. | P4 |
| `reproducer` | Reproduces on staging / local main in a browser or by request; writes `reproduction.json` (`agents/reproducer.md:10-45`). | Supported: G2 fallback class "browser run the harness starts in a signed-in session" (`R:157`). | fe `browser-verify` / `browser-session` (`:19`); `maestro-qa-plugin` testers for Maestro. | KEEP | G2 fallback |

## 3. Knowledge, playbooks, checklists and stated architecture

| Part | What it does today | Research verdict | Fit with our repos | Verdict | Maps to |
|---|---|---|---|---|---|
| `knowledge/hot.md` | 6-line hot context (`knowledge/hot.md:1-6`). | Supported: "a short map" (`R:60-62`). | No repo equal across repos. | KEEP | Context |
| `knowledge/index.md` | 34-note index (`knowledge/index.md:1-35`). | Supported: short map pointing into a tree (`R:62`). | fe has its own `kb/` (`N:53`); notes are cross-repo, so little overlap. | KEEP | Context |
| `knowledge/README.md` + notes | Format, quote check, person accepts notes (`knowledge/README.md:5-18`). | No direct evidence; quote check fits "evidence the agent cannot write" in spirit (`R:95`). | Must not copy repo rules (`R:178`); `maestro/python-repo-must-follow-rules.md` copies coach-builder `CLAUDE.md` rules. | KEEP but trim (drop notes that restate a repo `CLAUDE.md`). | none |
| `playbooks/*.json` (4 files, 410–595 lines) | Per repo: gates, `ci_only`, experts, rules, `never`, `ask_classes`, `llm_evals`, `local_env`, `ui_paths` (keys read from each file). | Supported: "gates map to existing commands in each playbook" (`R:74`); `ask_classes` drive G7 (`R:153`); experts drive P9 (`R:128`); `ui_paths` drive the browser trigger (`R:167`). | `rules` and `experts` copy text from repo files with source lines; they drift when the repo changes. | KEEP but trim: keep gates, `ask_classes`, globs; read `rules`/`experts` from the repo at run time (`shipwright capabilities` already does). | G5, G7, P9, triggers |
| `checklists/bug.json` | 15 items with evidence needs (`checklists/bug.json:7-158`). | See `bug` row. Item 13 runs two reviewers plus the repo review (`:133`), more than the report's one reviewer plus repo review (`R:152`). | Fits. | KEEP but trim: G1–G9 fixed, the rest triggered. | G1–G9 |
| `checklists/confirm.json` | Already-fixed path: red before, green on fix, verdict (`README.md:44`). | Supported: intake for already-fixed work (gap 2, `R:96`; fit row `R:78`). | Fits. | KEEP | G1 |
| `README.md` | Architecture and flow (`README.md:5-24`). | Bug flow line says "triage (cause ...) -> reproduce if unproven" (`README.md:17`); report and `bug.json:26` put the red command before any theory (`R:148`). | n/a | KEEP but fix `:17`. | none |
| `docs/design.md` | Principles 1–8 and parts (`docs/design.md:5-29`). | Principles 1, 3, 4, 5, 8 supported (`R:66`, `R:178`). `:29` "Nothing since 0.9.1 has run on a real ticket" is stale against `README.md:44` (PD-138497 ran items 1–15). `:26` has the same "reproduce when the code does not prove the cause" order as README. | n/a | KEEP but fix `:26`, `:29`. | none |

---

## (a) Subagents for a one-file frontend bug (AIDATASCI-5195 shape)

Ticket: Maestro roleplay admin validation, one `.ts` file and one spec in fe-workspace (`N:163`; `TODO.md:52`). The router gives `standard` with the `ui` signal (`scripts/route.py:21`, `:62-77`).

What the text asks for today:

| # | Step | Subagent | Source |
|---|---|---|---|
| 1 | Item 3, red in a browser | `reproducer` | `checklists/bug.json:26`; `agents/reproducer.md:3` |
| 2 | Item 8, recheck | fresh subagent running `claim-verify` | `checklists/bug.json:72` |
| 3 | Item 10, red test | fe `angular-expert` (or `test-author`) | `agents/chief.md:41` |
| 4 | Item 11, fix | fe `angular-expert` (can be the same spawn as 3) | `checklists/bug.json:106` |
| 5 | Verify before 13, UI criterion | `acceptance-verifier` | `checklists/bug.json:133`; `agents/chief.md:46` |
| 6–7 | Item 13, two axes | two fresh subagents (Standards, Spec) | `checklists/bug.json:133` |
| 8–14 | Item 13, repo review `fe-review` | up to 7 "one general subagent per pass" | `skills/pr-review/SKILL.md:16` |
| (15) | If any risk word fires | `interrogator` | `scripts/route.py:76` |

Count today: 6 to 7 at minimum (rows 1–7, with 3 and 4 merged or not), up to 14–15 with the `fe-review` passes and `interrogator`. The recorded run used 8 subagents and $6.12 under an older flow (`N:191`; `TODO.md:47`). `TODO.md:47` says a subagent cap (`SHIPWRIGHT_MAX_SUBAGENTS`, default 6) was added. A grep of `scripts/`, `hooks/` and `bin/` finds no such name: the cap is not in the code.

What the report's design needs:

| Step | Subagent | Report source |
|---|---|---|
| G2 red | none if a Jest spec can go red; `reproducer` only for the browser fallback | `R:148`, `R:157` |
| Fix + test | fe `angular-expert` (one spawn) | P9 `R:128` |
| Browser verification (triggered by `ui_paths`) | fe `browser-verify` or `acceptance-verifier` | `R:167` |
| G6 | one headless reviewer + `fe-review` | `R:152` |
| Claim recheck | not triggered (test at symptom level, one repo, no G7) | `R:166` |

Count: 3 (Jest red possible) or 4 (browser red needed), plus whatever `fe-review` spawns itself. No cost figure exists for the new design; a rerun of AIDATASCI-5195 with the optional steps off is the test the report asks for (`R:184`).

## (b) Duplication with repo-owned skills and agents

| Shipwright part | Repo-owned equivalent | Overlap | Action |
|---|---|---|---|
| `angular-nx-expert` (`agents/angular-nx-expert.md:19-26` copies fe standards) | fe `angular-expert`, `apollo-expert` (`N:51`) | Full. The fallback has no repo to serve. | REPLACE |
| `test-author` (fe part) | fe `angular-expert` writes specs; `dgx-test-runner` (`N:42`, `N:51`) | High | MERGE into `implementer` fallback |
| `acceptance-verifier`, `reproducer` browser part | fe `browser-verify` agent, `browser-session` skill (`N:47`); `maestro-qa-plugin` UI testers | Medium. Sign-in models differ (1Password vs agent-browser vault). | KEEP as fallback; call the repo agent first |
| `api-verifier` | Degreed `dg-pr-test` (PR env, 10+ scenarios, `N:96`); `maestro-qa-plugin` API testers | Medium (different env: local vs PR) | KEEP |
| `independent-reviewer` + `interrogator` + item 13 Standards/Spec | `fe-review`, `dg-pr-review`, `dg-maestro-review`, `cb-pr-review`, `review-prs-be` (12 `py-*` agents with judge) (`N:52`, `N:94`, `N:125-126`) | Medium. Standards axis repeats the repo review. | Keep one Spec reviewer; let the repo review own standards |
| `ux-critic` | `fe-review` (a11y, Apollo), `agent-browser a11y` | Medium | DROP |
| `dotnet-expert` rules (`:19-26`) | Degreed `CLAUDE.md`, `.claude/rules/`, `dg-backend-change` (`N:68-72`, `N:91`) | Rule text copied | Trim to grounding steps |
| `fastapi-expert` rules (`:18-25`) | coach-builder `CLAUDE.md`, `cb-*` (`N:112-116`, `N:125`) | Rule text copied | Trim |
| `blast-radius` (cross-repo part) | `py-contract-checker` in `review-prs-be` (`N:126`) | Low–medium | Trigger only; reuse the checker for Python |
| `triage` item 4a Datadog | Degreed `dg-datadog` (`N:93`) | None: Shipwright already defers to it (`skills/triage/SKILL.md:32`) | Keep the reuse |
| `investigate` | Degreed `dg-jira-investigate`, `dg-jira-readiness` (`N:93`) | Low; Shipwright is cross-repo and defers to repo skills (`skills/investigate/SKILL.md:23`) | KEEP |
| Whole bug/feature flow for .NET | dg-loop and `dg-jira-to-pr` (`N:87-92`) | High for .NET backend tickets | Run the bake-off first (`R:178`) |
| `knowledge/maestro/python-repo-must-follow-rules.md` | coach-builder `CLAUDE.md` | Copy | Drop the note |
| playbook `rules` / `experts` | repo `CLAUDE.md`, `.claude/agents`, `.claude/skills` | Copy with cites; drifts | Read at run time |

## (c) Instruction conflicts (both sides quoted)

1. **When to ask the person.**
   - `skills/ship/SKILL.md:19`: "never end a turn on a question at all: an ask-class question is recorded ... and written once in the final message AFTER the draft PR is open".
   - `skills/feature/SKILL.md:14`: "only an ask-class decision goes in one batch of questions now".
   - `agents/chief.md:39`: "There is no question here: every question was asked once at triage".
   - `skills/surface-map/SKILL.md:3`: "the open questions answered from code or handed to the human in one batch".
   - The report sides with one batched stop at the end of Phase 1 (`R:131`), which neither `ship` nor `chief` says.
2. **UX review for a bug.**
   - `skills/bug/SKILL.md:10`: "There is no surface map, plan document, plan review or UX review for a bug".
   - `agents/chief.md:46`: "UI ... -> `acceptance-verifier` ... then `ux-critic` ... The finish gate needs a pass per criterion and a UX review."
   - `skills/implement/SKILL.md:15`: "UI: `acceptance-verifier` in a browser, then `figma-verify` when there is a design, then `ux-critic`."
   - Code sides with `bug`: `scripts/taskstate.py:481` skips the UX need when a bug checklist exists.
3. **Plan for a bug.**
   - `skills/plan/SKILL.md:3`: "Use before implementing any feature or non-trivial bug fix"; `:10` "for a bug the accepted triage report (`.../proposal.md`)".
   - `skills/bug/SKILL.md:10`: "There is no ... plan document, plan review ... for a bug".
   - `skills/implement/SKILL.md:8`: "Precondition: ... approved criteria ... If not, go back to the plan skill."
4. **Shape of the code review.**
   - `checklists/bug.json:133`: "Two fresh subagents in parallel ...: Standards ... and Spec ... Then the repo's own review skill".
   - `agents/chief.md:48`: "`independent-reviewer` with the criteria and the diff command ... when `shipwright task show` lists it ... also `interrogator`".
   - `skills/feature/SKILL.md:22`: "attack the change in a fresh context" (every feature).
   - `skills/pr-review/SKILL.md:10`: "`interrogator` runs only when `shipwright task show` lists it for this route" (`scripts/route.py:76`: high-risk or contract only).
5. **Where to reproduce a bug.**
   - `skills/triage/SKILL.md:19`: "The ticket's environment ... is the first place to reproduce."
   - `skills/local-verify/SKILL.md:12`: "use staging in a real browser (always https://staging.degreed.com)".
   - `agents/reproducer.md:16`: "Reproduce in a real browser on staging".
6. **Where a fix is checked.**
   - `skills/browser-verify/SKILL.md:26`: "A fix is checked on the served branch, never on staging".
   - `agents/acceptance-verifier.md:15`: "Use local or staging only."
   - `agents/design-verifier.md:10`: "the environment the human arranged (local or staging, never production)".
7. **Which browser tool the reproducer uses.**
   - `agents/reproducer.md:19`: "Use the repo's own browser tools when it has them (fe-workspace: the `browser-session` skill and the `browser-verify` agent)".
   - `skills/browser-verify/SKILL.md:8`: "The `reproducer` ... start here. Do not rebuild these steps in your own words."
   - `browser-session` needs the person to name a 1Password item (`N:47`), against `agents/reproducer.md:28` "Never type or ask for a password or token."
8. **Figma tolerance.**
   - `skills/figma-verify/SKILL.md:12`: "Agree the tolerance with the human once".
   - `skills/ship/SKILL.md:19`: "Never end a turn ... on a question at all".
9. **Default observability lane.**
   - `skills/investigate/SKILL.md:24`: "With `none` or no tool, record `observability logs` as not_checked".
   - `skills/triage/SKILL.md:32`: "with none named use `staging`".
10. **Order of red command and cause (architecture docs vs checklist).**
    - `README.md:17`: "triage (cause, Datadog, claim recheck) -> reproduce if unproven".
    - `docs/design.md:26`: "triage ... -> (reproduce on staging when the code does not prove the cause)".
    - `checklists/bug.json:26`: "Before reading code for a theory, build one command that ... asserts the user's exact symptom".
11. **Status claims.**
    - `docs/design.md:29`: "Nothing since 0.9.1 has run on a real ticket".
    - `README.md:44`: "Items 1 to 15 ran end to end to a draft PR on PD-138497 (2026-11-18)."
12. **Subagent cap.**
    - `TODO.md:47`: "the guard counts subagents per run (`SHIPWRIGHT_MAX_SUBAGENTS` ... default 6)".
    - `scripts/guard.py`: no such name (grep of `scripts/`, `hooks/`, `bin/` finds none).
13. **Comment syntax.** `agents/fastapi-expert.md:15`: "one short single-line `//` comment" in a Python agent. Python uses `#`.
14. **Plan step numbers.** `skills/plan/SKILL.md:17` and `:20` both start "3a."; order on the page is 2a, 3a, 3, 3a, 4, 4b, 4a.

## (d) What the two-phase design needs that no skill covers today

| Need | Report source | Closest today | Gap |
|---|---|---|---|
| **Phase 1 data-points skill for bugs** (P1–P10 in one checked file, equal to the feature surface map) | `R:114-129` | Bug items 1–8 spread over `bug.json`, `triage`, `claim-verify`; feature has `surface-map` + `change-proposal.md` | No single bug file holds P2, P6, P7, P8, P9, P10. One schema should serve bug and feature. |
| **`plan.json` made by the CLI** (gates inserted, triggered steps added, agent may add, never delete) | `R:131` | Markdown plan (`skills/plan/SKILL.md:26`); fixed 15 items | Not built. |
| **G1 intake** (open PRs, linked tickets, `main` history for the same fix, output stored by the CLI) | `R:147` | `triage start` lists open PRs (`skills/investigate/SKILL.md:17`); `confirm.json` for already fixed | No linked-ticket or duplicate-ticket search; output not stored as gate evidence. |
| **P6 proof plan** (per criterion: command or fallback class) | `R:126` | `verify_areas` in change proposal (`change-proposal.md:16`) | Not for bugs; not checked against playbook commands. |
| **P7 prerequisite probe at the start** (sign-in per host, PR deploy, dev keys, stack, tokens) | `R:127` | `setup` / `doctor`, `local-verify` machine check, `browser check` | Spread over three places; run late (at verify), not in Phase 1. |
| **P8 baseline gates on `main`** for Jest and xUnit | `R:99`, `R:128` | pytest only (`N:182`) | Jest and xUnit not built. |
| **P9 brief checker** (each brief names repo agent and standards files) | `R:100`, `R:128` | `Repo experts:` line refused if absent (`skills/plan/SKILL.md:24`) | Bugs have no plan, so no check; briefs themselves are not checked. |
| **G3 test lock** (hash the red test; edit reopens) | `R:149` | Items 11–14 reopen on any change (`skills/bug/SKILL.md:27`); `integrity.py` | No hash lock on the test file. |
| **Harness-run evidence tied to a tree hash** (`shipwright run G2 -- cmd`) | `R:95`, `R:174` | Agent passes `--run CMD` and the CLI checks it (`skills/bug/SKILL.md:18`) | Q1–Q10 proposed, not built (`N:257-260`). |
| **Headless reviewer started by the CLI** | `R:152` | Chief spawns `independent-reviewer` (`agents/chief.md:48`) | Not built. |
| **Proof section in the PR body written by the CLI** | `R:139` | `task pr` fills the template (`skills/pr-review/SKILL.md:9`) | Agent writes the body; no locked section. |
| **Ablation / behaviour evals for items 9–15** | `R:101`, `R:178` | `evals/` covers 4 cases, not 9–15 (`README.md:44`) | No skill or eval to retire optional steps. |
| **Observability data point and post-merge check** | see section f | `triage:32`, `investigate:24` | No stored query; no post-merge check. |

## (e) Instruction size a run loads, and what to cut

Counts from `wc` on the files. Lines are long (113 lines in skills and agents exceed 400 characters), so words are the better measure.

| Run | Files loaded in the main thread | Lines | Words |
|---|---|---|---|
| Bug | `ship`, `chief`, `bug`, `triage`, `claim-verify`, `browser-verify`, `local-verify`, `blast-radius`, `pr-review`, `hot.md`, `index.md` | 376 | 11,113 |
| Feature | `ship`, `chief`, `feature`, `surface-map`, `plan`, `standards.md`, `implement`, `drift-check`, `blast-radius`, `local-verify`, `browser-verify`, `pr-review`, `hot.md`, `index.md` | 438 | 12,421 |
| Bug subagents (Shipwright text only) | `reproducer` + `browser-verify`; `claim-verify`; `acceptance-verifier` + `browser-verify`; `independent-reviewer` × 2 | 277 | 5,203 |

Not counted: `checklists/bug.json` (166 lines, 1,800 words; shown one item at a time by `shipwright step`), playbook text in briefs (410–595 lines per repo), hook injections, and the repo's own files the experts must read (fe Tier 1 files, `CLAUDE.md`).

Largest files: `chief.md` 2,192 words, `triage` 1,884, `ship` 1,604, `feature` 1,582, `investigate` 1,451, `plan` 1,272, `bug` 1,255.

What to cut:
- `ship` vs `chief`: the "resolve, don't ask" rule, the epic rule and the ask-class exception appear in both (`skills/ship/SKILL.md:19`, `:24`; `agents/chief.md:13-20`). Keep one copy. About 600 words.
- `chief.md:33-41` repeats bug and plan rules already in `bug` and `plan`. Keep a pointer. About 700 words.
- Repeated paragraphs: the "repo review rules are write rules" + comment rule paragraph is in four expert agents (`angular-nx-expert:15-16`, `dotnet-expert:15-16`, `fastapi-expert:14-15`, and shortened in `implementer:28`, `test-author:28`). The "Stay inside your task" paragraph is in five agents. The "Browser notes" paragraph is in `acceptance-verifier:38` and `reproducer:47` and `browser-verify:31`. Move each to one shared file. About 900 words.
- `implement` (894 words) once merged into `feature`.
- `angular-nx-expert` (962), `interrogator` (392), `ux-critic` (373) if replaced or dropped.
- Copied repo rules in `dotnet-expert:19-26` and `fastapi-expert:18-25` (about 400 words).
- Bug process items 4, 5, 7, 8 and their `triage` how-to become load-on-trigger (most of `triage`'s 1,884 words).
- Estimated main-thread bug load after cuts: about 6,000–7,000 words (estimate, not measured).

## (f) Observability

What the plugin does today:

| Where | What it says | Cite |
|---|---|---|
| `investigate` | Lane setting `observability: none|staging|release|production`; load the Datadog server guide and Degreed `dg-datadog`; lookups with `execute_code`, read-only, ticket window plus a contrast window; write exact query, env and window into `evidence_sources`; with `none` or no tool record `not_checked` with the query. | `skills/investigate/SKILL.md:24`, `:34` |
| `triage` item 4a | Datadog "usually has the failure on record"; use `dg-datadog` for `env`, `source`, `@seid`, UTC; count, first seen, deploy line-up; if not connected "this is not a stop"; default lane `staging`. | `skills/triage/SKILL.md:32` |
| `bug.json` item 6 | "the recorded failure in Datadog when it is connected (the query, a count, first seen ...)". | `checklists/bug.json:55` |
| `bug.json` item 3 | A replay "of a captured request or log" is one way to go red. | `checklists/bug.json:26` |
| `chief` | 22 Datadog read tools in the frontmatter; no step in the body uses them by name. | `agents/chief.md:4` |
| Other agents | No Datadog tools (`reproducer`, verifiers, reviewers: `tools: Read, Grep, Glob, Bash`). | `agents/reproducer.md:4` etc. |
| `feature` | "observability" is one lens in the challenge step only. | `skills/feature/SKILL.md:16` |
| Code | No script reads or sets the `observability:` lane (grep of `scripts/` finds no match). The lane exists only as text. | `scripts/` |
| Post-merge | `shipwright outcome KEY` records merge and later edits only. | `skills/ship/SKILL.md:26` |
| Repo skill | Degreed `dg-datadog` holds the conventions; Shipwright reads it, does not copy it (correct reuse). | `N:93` |

Research position: the report has no observability gate. Indirect support only: Ramp checks backend changes by "reviewing telemetry" (`inhouse_factories.md:75`); OpenAI's Codex harness exposes telemetry to agents (`design_guidance.md:127`); agent merges need a follow-up fix within 30 days at 4.1% vs 2.6% (`R:37`; `verification_outcomes.md:18`). So a post-merge check is an inference, not a measured result.

Where it belongs in the two-phase design:
- **Phase 1, new data point "P3b recorded failure"** (inside P3 "behaviour on main"): for a bug, the exact Datadog query, env, time window, count, first seen, one trace id, and the deploy or commit it lines up with. A finding with no match is also recorded with the query. The CLI stores the query text and a hash of the result; values from logs stay out (shape and count only, as `skills/triage/SKILL.md:49` says).
- **Phase 1, P7 prerequisite**: Datadog tool connected and lane permitted, probed at the start, so "not connected" is known before Phase 2.
- **Phase 1, P6 proof plan**: name the log query or metric that must drop to zero (or not rise) after deploy, with its P3b baseline.
- **Phase 2, G9 handoff and PR proof section**: list "what to watch after merge": the query, the env, the baseline count.
- **Post-merge**: extend `shipwright outcome KEY` to rerun the P3b query on staging after the merge reaches staging (staging deploys from main, `agents/reproducer.md:17`) and compare with the baseline. Read-only. Report the result to the person; no Jira write.

Gaps:
1. A bug can close item 6 with no log check at all: "when it is connected" (`checklists/bug.json:55`) and "this is not a stop" (`skills/triage/SKILL.md:32`). The handoff does not have to show this as unverified.
2. The query is free text in a note; the CLI does not store it as structured evidence, so the bug path keeps less than the investigate path (`evidence_sources`, `skills/investigate/SKILL.md:24`).
3. No fix names a metric or log query to watch, and nothing checks it after merge (`skills/ship/SKILL.md:26`).
4. Features have no observability data point; new endpoints are not checked for the repo's tracing rules except through the review (assistant `@tracer.wrap` rule, `playbooks/degreed-assistant.json:169`; coach-builder billable-logging rule, `playbooks/degreed-coach-builder.json:246`).
5. The two lane defaults conflict (section c, item 9), and no code sets the lane.
6. Only the chief has Datadog tools. A subagent that reproduces a bug cannot read the log at the moment of the symptom; it saves browser `console` and `network` only (`agents/reproducer.md:29`).
