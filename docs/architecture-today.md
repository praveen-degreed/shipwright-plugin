# Shipwright architecture, as of commit 59b116b (2026-11-05)

Generated from the files in `plugins/shipwright/`, not from memory. Mermaid renders on GitHub.

## 1. Whole system

```mermaid
flowchart TB
  subgraph Entry["Entry points"]
    T["Terminal: say 'shipwright PD-123'"]
    D["shipwright-driver (headless, budget/time limits, checkpoints)"]
    SL["slack_bridge.py (optional)"]
    JL["jira_listener.py (optional)"]
  end

  subgraph Hooks["Hooks (hooks.json) - enforcement"]
    H1["UserPromptSubmit: prompt_hint.py"]
    H2["SessionStart: session_start.py"]
    H3["PreToolUse: guard.py (Bash/Read/Write/Edit)"]
    H4["PreToolUse: scope.py (edits only in allowed phases)"]
    H5["PostToolUse Bash: post_task.py"]
    H6["Stop: finish_gate.py (cannot stop with unmet items)"]
  end

  subgraph Core["Core scripts"]
    SW["sw.py CLI (1,790 lines): checkers, gates, conform, design-compare, stack, epic, pr"]
    TS["taskstate.py: .shipwright/task.json state machine"]
  end

  subgraph Skills["Skills (17)"]
    SK["ship (entry), triage, research, understand, surface-map, plan, implement, angular-build, dotnet-build, sql-build, python-build, blast-radius, drift-check, figma-verify, pr-update, epic, local-verify"]
  end

  subgraph Agents["Agents (15)"]
    CH["chief (opus): orchestrates"]
    AG["14 specialists, see section 3"]
  end

  RT["Router route.py: class, steps, budget"]
  PB["Playbooks (4): fe-workspace, Degreed, degreed-coach-builder, degreed-assistant"]
  EXT["External: Jira CLI, Figma, git/gh, local-stack, ai_native test skills"]

  T --> H1 --> SK
  D --> CH
  SL --> D
  JL --> D
  SK --> CH
  CH --> AG
  CH --> SW
  AG --> SW
  SW <--> TS
  SW --> PB
  CH --> RT
  RT --> SW
  D -. "route budget per leg" .-> RT
  H3 & H4 & H5 & H6 --> TS
  SW --> EXT
```

## 2. Task state machine (phases in order)

```mermaid
flowchart LR
  R[route] --> A[triage: light or full] --> B[research, opt-in] --> C[surface-map] --> D["plan + plan-reviewer gate"]
  D --> E[access] --> F[test-first] --> G["implement + gates"]
  G --> H["verify-api / verify-ui"] --> I[design-check] --> J[ux-review]
  J --> K[blast-radius] --> L[review] --> M[finish] --> N[handoff]
  D -. "human approval checkpoint" .-> D
```

The router sets class and tier before any step is paid for. `small` is set by the router only for a test or docs only scope (enforced by approve, the scope hook and the finish check), or by a named human; it drops the plan-reviewer requirement and the heavy triage.

## 3. Agents (15) with model and tools

| Agent | Model | Tools | Phase / job |
|---|---|---|---|
| chief | opus | Agent, Read, Grep, Glob, Bash, Write | Orchestrates all phases; 8.3 KB prompt |
| rca | opus | read-only + Bash | Root cause in triage |
| claim-verifier | opus | read-only + Bash | Independently checks triage claims |
| researcher | opus | read-only + Bash + Web | Opt-in research |
| plan-reviewer | opus | read-only + Bash | Fresh-context plan gate |
| independent-reviewer | opus | read-only + Bash | Review phase |
| ux-critic | opus | read-only + Bash | UX review of UI work |
| repo-mapper | sonnet | read-only + Bash | Surface map / repo knowledge |
| reproducer | sonnet | read-only + Bash | Reproduces bug |
| test-author | sonnet | + Edit, Write | Test-first |
| implementer | sonnet | + Edit, Write | Implement |
| api-verifier | sonnet | read-only + Bash | Verify API |
| acceptance-verifier | sonnet | read-only + Bash | Acceptance via ai_native test skills |
| design-verifier | sonnet | read-only + Bash | Figma vs computed styles |
| interrogator | sonnet | read-only + Bash | Standard-tier challenge of the change |

7 of 15 agents run on opus. That is the largest known cost lever (see `docs/improvement-plan.md`).

## 4. Skills (15), by layer

| Layer | Skills |
|---|---|
| Entry | ship |
| Understand | triage, research, understand, surface-map |
| Plan | plan (+ standards.md) |
| Build | implement, angular-build, dotnet-build, sql-build, python-build |
| Verify | figma-verify, blast-radius, drift-check |
| Deliver | pr-update |
| On demand | epic (program mode), local-verify (local stack, acceptance tools) |

## 5. Tools and scripts

| Piece | What it does |
|---|---|
| `bin/shipwright` | Wrapper for `sw.py` |
| `bin/shipwright-driver` | Wrapper for `swdriver.py` (also `slack`, `jira`) |
| `route.py` | The router: `decide()` and `escalate()`; records each ticket's budget in the run folder |
| `sw.py` | triage/research/pack/surface/playbook checkers; `task` subcommands (gates, criteria-check, review, handoff, pr, pr-update ...); `conform`, `design-compare`, `epic`, `stack`, `delivery`, `lesson`, `profile`, `repos`, `checkpoint` |
| `taskstate.py` | Task state, unmet-item computation, phase blocks |
| `swdriver.py` | Headless chief runs: start, answer, resume, tail, watch, epic run |
| `slack_bridge.py`, `jira_listener.py` | Optional; fail closed without named approvers |
| `managed-settings/` | Org-wide settings template (not part of the plugin runtime) |

## 6. Hook enforcement summary

| Hook | Blocks / does |
|---|---|
| guard.py | Dangerous Bash and out-of-bounds file access |
| scope.py | Edits outside the allowed phase |
| finish_gate.py | Stop while required items are unmet (with loop guard) |
| prompt_hint.py | Routes "shipwright + ticket" to `ship`; phase hints |
| session_start.py | Loads task context |
| post_task.py | Records results after Bash |

## 7. Known gaps (honest)

- Never run on a real ticket with a real approver; all recorded runs used `sim-approver`.
- No per-agent cost telemetry; cost can't be attributed inside a leg.
- Router measured on one ticket only (H2H-1: $5.93 to $0.88). Budgets ($0.75 / $4 / $8) are initial guesses; the cap applies per leg.
- Local stack verified for .NET and Python from main, but not yet wired to a real task.
- No CI on this repo; `sw.py` is a 1,845-line single file.
