# Shipwright plugin (degreed-harness marketplace)

A Claude Code plugin that wraps normal sessions with Degreed's engineering harness: enforced guard rails, bug triage,
and (next) the end-to-end delivery workflow. It is **self-contained**: no Python install, no second repo. The earlier Python
engine (`praveen-degreed/shipwright`) is frozen and is not used.

**Status: v0.2.** Works now:
- **Guard hook:** blocks secrets, force pushes, pushes to protected branches, merging, publishing, destructive deletes.
- **Bug triage:** the `triage` skill with three agents (`rca`, `claim-verifier`, `reproducer`), Jira CLI intake, a report
  checker that verifies every citation against the real files, and test-user profiles that never hold a secret.
- **`shipwright` command** (bare, on the Bash PATH while the plugin is enabled): `triage start|check`, `profile ...`, `repos`.
  Plain Python 3.9+ standard library.

Next: the delivery workflow (gates, independent review, draft PR) and the finish-gate hook.

## Install
```
claude plugin marketplace add praveen-degreed/shipwright-plugin
claude plugin install shipwright@degreed-harness
```
or for development: `claude --plugin-dir plugins/shipwright`.

Needs the Jira CLI (`jira`, logged in) for ticket intake. State (profiles, triage folders) lives in `~/.shipwright`
(`SHIPWRIGHT_HOME` to change it); the repos are found under `~/Degreed` (`SHIPWRIGHT_REPOS_ROOT` to change it).

## Principles
- The repo's own `CLAUDE.md`, skills and reviewers win; this plugin calls them and does not copy them.
- Rules live in hooks and code, not in prompts.
- Nothing is merged, deployed or pushed to a protected branch. PRs are drafts a human opens.

## Test
`python3 -m pytest tests -q`
