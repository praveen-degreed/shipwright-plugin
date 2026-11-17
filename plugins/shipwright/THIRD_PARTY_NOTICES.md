# Third-party notices

Shipwright adapts ideas and text structure from open-source projects (EGM, PStack, Ponytail below). Each adaptation is rewritten for
Shipwright's workflow (our phases, hooks, CLI and playbooks); none is a verbatim copy of a whole skill, and those files contain no
executable code. One piece of executable code is copied: the local-stack tool, listed last.

## Elephant-Goldfish Model (EGM)
- Source: https://github.com/google/elephant-goldfish-model, commit 0dfb5bf (2026-11-04)
- License: Apache License 2.0 (https://www.apache.org/licenses/LICENSE-2.0). Not an officially supported Google product.
- Adapted into: `skills/plan/standards.md` (the Alternatives Rule from `resources/document_standards/feature-spec-standard.md`, the
  Zero-Decision Rule from `implementation-readiness-standard.md`, the zoom-out standard from `zoom-out-standard.md`) and
  `skills/drift-check/SKILL.md` (from `skills/egm-drift-report/SKILL.md`), and `skills/understand/SKILL.md` with `agents/repo-mapper.md` (from
  `skills/egm-bootstrap/SKILL.md`: per-area contracts of interface, invariants and side effects, every entry cited, nothing inferred from
  names, a read-only scout, leaves first), and `skills/feature/SKILL.md` (from `egm-brainstorm`: the drill questions, the lenses, critique first, alternatives with
  rejection reasons; from `egm-draft`: every file listed, no code, nothing left to decide; from `egm-review` and `egm-review-loop`: fresh-context reviewers, a reviewer that fails did not review,
  settled findings, two clean rounds or five rounds).
- Changes: the interactive gates (readiness, per-section approval, resolve choices, handoff) are removed: the agent chooses the simplest fitting option and records it as an assumption, and the review loop runs with no human in it; for bootstrap, packs are scoped to a ticket's areas and stored outside the repo (no README files are written into repositories) and a
  checker verifies each cited symbol on disk; condensed and reworded; tied to Shipwright's plan approval, scope hook and acceptance criteria; the drift check compares
  the approved plan and criteria with the code, and a repo knowledge pack with the code.

## PStack (cursor/plugins, `pstack`)
- Source: https://github.com/cursor/plugins/tree/main/pstack, commit bb68f23 (2026-11-03)
- License: MIT, Copyright (c) 2026 Lauren Tan.
- Adapted into: `skills/blast-radius/SKILL.md` (from `skills/blast-radius`: the "how sure are you" ladder and proving the one fact
  by running code), the test-first guardrails in `skills/implement/SKILL.md` (from `skills/tdd`), the proof-by-run rules in
  `agents/interrogator.md` (from `skills/interrogate`), and the principles added to the reviewer and implementer (from
  `principle-prove-it-works` and `principle-fix-root-causes`), and `skills/feature/SKILL.md` (from `architect`: design it twice, the caller's usage first, the red flags, the rationale sections; from
  `interrogate`: a finding survives only when a run proves it; from `show-me-your-work`: the append-only decision log; from `principle-sequence-verifiable-units`, `tdd`, `principle-attack-the-premise`,
  `principle-subtract-before-you-add` and `in-your-own-words`).
- Changes: removed Cursor-specific steps (arena, worktree fan-out, unslop, model names, the transcript audit); rewired to Shipwright's task state, CLI and agents; the decision log is kept under `.shipwright/` with no helper script.

## Ponytail (DietrichGebert/ponytail)
- Source: https://github.com/DietrichGebert/ponytail, `skills/ponytail/SKILL.md` (read 2026-11-09)
- License: MIT.
- Adapted into: the "Smallest complete change" paragraph in `skills/implement/SKILL.md`, the reach and "skip or reuse first" lines in `skills/plan/SKILL.md`, and the size-and-reach check (3b) in `agents/independent-reviewer.md`.
- Changes: paraphrased and shortened; dropped the always-on hooks, the lite/full/ultra levels and the "question the request" mode (a human decides in Shipwright); tied to Degreed's own rules (Central Package Management, existing projects).

The MIT and Apache-2.0 license texts apply to the adapted portions; see the source repositories for the full texts.

## Local stack tool (copied, with changes)
- Files: `tools/local-stack/stack.py` and `tools/local-stack/shim/sitecustomize.py`.
- Source: https://github.com/dfranklin07/ai_native, `tools/local-stack/`, last changed 7d4bdcc (2026-11-05). Author: David Franklin.
- License: the source's plugin manifest declares MIT; its repository has no separate LICENSE file. The copy keeps that notice here.
- Changes: the stack root and the state folder come from `SHIPWRIGHT_STACK_ROOT` and `SHIPWRIGHT_STACK_HOME` (default stack root `<repos root>/local-stack`, state under `~/.shipwright/local-stack`) instead of the folder the file sits in; an optional legacy environment file path was replaced. Behaviour is otherwise unchanged. Reviewed before copying: it reads credentials only from the developer's own `.env`, `az` login and App Config, and puts them into child processes, never into output or state.

## Matt Pocock's skills (mattpocock/skills)
- Source: https://github.com/mattpocock/skills (read 2026-11-16)
- License: MIT, Copyright (c) Matt Pocock.
- Adapted into: `checklists/bug.json` (from `engineering/diagnosing-bugs`: a command that goes red on the bug before any theory, the order of ways to build one,
  minimising the repro, 3 to 5 falsifiable hypotheses, tagged debug logs removed before done, a regression test only at a correct seam and "no correct seam is
  itself the finding", re-running the original loop after the fix; from `engineering/code-review`: Standards and Spec reviewed by separate fresh agents and
  reported unmerged; from `engineering/pr`: a summary as the smallest picture, before and after evidence, merge danger as a one-way or two-way door and blast
  radius) and `skills/bug/SKILL.md` (from `in-progress/chief-of-staff`: date every entry and supersede rather than rewrite).
- Changes: rewritten as checklist items whose evidence the `shipwright step` CLI checks; the user checkpoints (agree seams, show hypotheses) become recorded
  defaults because Shipwright asks nothing mid-run; no text copied beyond short phrases.

## Ideas in the stack experts (paraphrased, no text copied)
Shipwright's own `dotnet-expert`, `fastapi-expert` and `angular-nx-expert` agents carry a few one-line checks whose ideas come from vendor-owned agent skills. Each is paraphrased and tied to the repo's own rules; the survey is in `docs/research/expert-agents.md` (paraphrase only; if wording is ever copied beyond a short phrase, ship the source's MIT notice).
- `dotnet-expert`: evidence-gated data-access findings, keep query behaviour when changing a query, no EF advice on stored-procedure paths. Source: https://github.com/dotnet/skills (MIT, Copyright (c) .NET Foundation and Contributors).
- `fastapi-expert`: no blocking call inside `async def`; "no change needed" is a valid review result. Source: the FastAPI agent skill in https://github.com/fastapi/fastapi (MIT, Copyright (c) 2018 Sebastian Ramirez).
- `angular-nx-expert`: read the installed versions first, no state propagation in `effect()`. Source: https://github.com/angular/skills, built from https://github.com/angular/angular (MIT, Copyright 2026 Google LLC). Resolved Nx project configuration and generator use: https://github.com/nrwl/nx agent skills (MIT, Copyright (c) 2017-2026 Narwhal Technologies Inc.).

