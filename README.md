# Shipwright plugin (degreed-harness marketplace)

A Claude Code plugin that wraps normal sessions with Degreed's engineering harness: enforced guard rails, an end-to-end
delivery workflow, and the `shipwright` CLI (gates, independent review, browser checks, evidence, draft PRs).

**Status: v0.1, skeleton.** What works now: the guard hook (blocks secrets, force pushes, pushes to protected branches,
merging, publishing, destructive deletes) and the `shipwright` command on the Bash PATH. The `ship` workflow skill is a
placeholder until the design is approved.

## Install
```
claude plugin marketplace add praveen-degreed/shipwright-plugin
claude plugin install shipwright@degreed-harness
```
or for development: `claude --plugin-dir plugins/shipwright`.

The CLI engine is a separate repo, `praveen-degreed/shipwright`. Set `SHIPWRIGHT_HOME` to a checkout (default
`~/Degreed/shipwright`).

## Principles
- The repo's own `CLAUDE.md`, skills and reviewers win; this plugin calls them and does not copy them.
- Rules live in hooks and code, not in prompts.
- Nothing is merged, deployed or pushed to a protected branch. PRs are drafts a human opens.

## Test
`python3 -m pytest tests -q`
