---
name: understand
description: Build or refresh a cited knowledge pack for the repo areas a ticket touches: public interface, invariants and side effects tied to file and line. Use before mapping surfaces, or when a repo area is unfamiliar. Cheap and scoped to the ticket, never a whole-repo sweep.
---

# Understand (repo knowledge)

One chain, three parts with one job each: this skill decides which areas and when a pack is fresh, the `repo-mapper` agent writes each pack, and `shipwright:surface-map` uses the packs to map a ticket to surfaces. None of them does another's job.

Adapted from EGM's bootstrap (Apache-2.0, see THIRD_PARTY_NOTICES.md): per-area contracts of interface, invariants and side effects, every entry cited,
nothing inferred from names. Unlike EGM we do not write README files into the repo and we do not sweep the tree: packs are scoped to
the areas a ticket touches and live in `$SHIPWRIGHT_HOME/packs/<repo>/<area>.json`.

1. **Reuse a pack if it is fresh:** `shipwright pack status <pack> --root <repo>` lists cited files changed since its commit. Fresh means reuse; stale
   for a few files means re-map just those areas.
2. **Find the areas:** from the ticket and the repo's CLAUDE.md, pick the smallest set of directories or features (usually 1 to 4).
   Use code intelligence where it is installed (the Anthropic LSP plugins: typescript-lsp, pyright-lsp, csharp-lsp) and ripgrep; prefer
   searching to reading everything. If more than 15 directories look relevant, stop and ask the human to narrow it.
3. **Map each area** with the `repo-mapper` agent (read-only, fresh context). Give it the repo path, the area, the output path, and the full path of the
   `shipwright` command (it may not be on the agent's PATH). Output `$SHIPWRIGHT_HOME/packs/<repo>/<area>.json`.
4. **Check it:** `shipwright pack check <file> --root <repo>` verifies each citation and that each symbol is near its line. Do not use a pack that fails.
5. Hand the packs to `shipwright:surface-map`. A pack is evidence about the code at its commit, not a rule: the code wins when they disagree.
