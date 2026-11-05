---
name: angular-build
description: Build or change frontend code in fe-workspace (Angular 22, Nx, Apollo design system): load the repo's own standards and experts, implement with the Figma design when given, keep to the cited rules, and verify. Use for any fe-workspace change after the plan is approved.
---

# Angular build (fe-workspace)

Order of work. The repo's own `angular-expert` agent does the implementing: the main thread orchestrates (that is the repo's rule).

1. **Load the standards first:** `shipwright playbook show --dir <worktree>` (rules, experts, never-list), and read `kb/repo-instructions/lifecycle.md` and
   `kb/repo-instructions/standards/angular.md` as the repo's CLAUDE.md requires. Read the approved plan, the surface map and the knowledge pack for the touched areas.
2. **Design source of truth:** if the ticket has a Figma link, record it (`shipwright task figma --url ...`) and read the design with the Figma MCP
   (design context, variables, screenshots) before writing markup. No Figma link means the repo's design standard (`kb/repo-instructions/standards/design.md`) and
   existing Apollo components are the design.
3. **Implement through the repo's experts:** `angular-expert` (components, signals, forms), `apollo-expert` (design system components and tokens; `apollo-usage`
   skill), `dgx-a11y-warn` (accessibility), `pm-expert` only for product questions. Hand each a brief with the files in scope and the rules below.
4. **The rules that matter most** (each is cited in the playbook; `shipwright conform` checks the mechanical ones on your added lines): signals and
   `input()/output()/model()`, no explicit `standalone: true` or OnPush; Tailwind in templates with `class`/`style` bindings, no `ngClass`/`ngStyle`, no
   component stylesheets; Signal Forms for new forms; Apollo components over hand-rolled markup or raw Material; relative imports inside a library, barrel imports
   across libraries; user strings through `translateWithDefaults` or the `dgxTranslate` pipe (English default first; register new keys with the `i18n-push` skill); sanitise rich HTML;
   WCAG 2.2 AA with no template a11y lint errors and never an `eslint-disable` for an a11y rule.
5. **Tests:** `test-author` agent writes specs: no `NO_ERRORS_SCHEMA`, `CUSTOM_ELEMENTS_SCHEMA` or `as any`; mock console output. Run only targeted jest for the changed specs
   (`dgx-test-runner` skill). The repo forbids `nx test`, `nx affected -t test` and `run-many --all` locally.
6. **Gates, in the repo's own way:** `nx lint <touched project>` only, never the whole workspace; one `nx affected -t build` at the end, never mid-flight; never run
   `nx format:check` or prettier by hand (lint-staged formats at commit); `shipwright conform` for the cited mechanical rules.
7. **UI proof and design match:** `shipwright:figma-verify` when a design exists, `acceptance-verifier` for every criterion, `ux-critic`, and `fe-review` (the repo's review skill) print-only.
8. **Commits and PR text:** conventional commits with a scope from the commitlint list; PR title starts with a Jira key (`PD-123: ...`); write in Simplified Technical English.
