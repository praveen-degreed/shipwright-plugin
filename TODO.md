# Shipwright plugin: todo

Learnings from PStack and EGM mapped to layers (see docs/design.md). Status as of this file.

- [x] Guard hook (secrets, force push, merge, publish, destructive deletes)
- [x] Intake: Jira CLI reader, untrusted text
- [x] Triage: RCA (how-sure ladder), independent claim verifier, human Q&A, reproducer, report checker
- [x] Task state `.shipwright/task.json` (scope, approved criteria, gates, review, bug repro test)
- [x] Finish gate (Stop hook, loop guard): cannot stop an active task with unmet gates
- [x] Scope hook (PreToolUse): edits outside the approved scope are denied
- [x] `shipwright task` commands: init, approve, repro-test, gates (records real exit codes), review, show, done
- [x] Plan skill: Alternatives Rule + Zero-Decision Rule + zoom-out (features), human approves criteria
- [x] Implement skill: failing test first for bugs (PStack), repo's own experts
- [x] Ship skill: the end-to-end flow tying the phases together
- [x] Independent reviewer subagent: fresh context, sees diff + criteria only (EGM goldfish)
- [ ] SessionStart context hook (repo rules, active task summary)
- [ ] `verify` (browser check for UI) and `pr` (draft PR after explicit approval) commands
- [ ] Repo layering: call each repo's own reviewers, test runners, browser-verify
- [ ] Evaluate the reviewer and skills with `claude plugin eval`
- [ ] Managed-settings pack + install guide
- [ ] Triage end to end on a real bug on staging (AIDATASCI-5418 waiting on the human's answers)
- [ ] One real ticket per repo, scored
- [ ] Plugin icon (cosmetic)
