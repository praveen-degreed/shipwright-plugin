# Plan: faster code answers without stale knowledge

> Appendix of `docs/PLAN.md`, the single source of truth. If this file disagrees with PLAN.md, PLAN.md wins. Conditional work: nothing here is needed for change sets B to F; X2 is the same task as T2 in `docs/no-stop-plan.md`. **X3 to X8 are deferred** (`PLAN.md` Phase 4): X1's measurement decides whether searching is the problem.

Written 2026-11-13. Status: nothing here is built. Companion to `docs/improvement-plan.md` (W12) and `docs/no-stop-plan.md` (T2 `shipwright resolve`).

## 1. The question

Can Shipwright answer "where is this and how does it work" faster by capturing knowledge of the code during setup, instead of grepping each time, and how do teams keep such a capture fresh when main changes many times a day?

## 2. What I measured here (Verified, 2026-11-13, one machine)

Read-only timings on each repo's `origin/main` through git (`git grep -n -I "approved_by" origin/main`, output discarded; `git ls-tree -r origin/main` for every file's blob id):

| Repo | Files | One `git grep` | `ls-tree` of all blob ids |
|---|---|---|---|
| fe-workspace | 18,222 | 0.71 s | 0.06 s |
| Degreed | 35,846 | 1.24 s | 0.08 s |
| degreed-coach-builder | 1,879 | 0.12 s | 0.05 s |
| degreed-assistant | 338 | 0.05 s | 0.04 s |

Caveats: one term, one run each, warm file cache, one laptop. I did not time agent turns, which is where most of the wall time in a run goes.

**Reading.** A repo-wide search costs about one second even on the 36k-file monolith. An index cannot save much on raw search. The latency people feel is more likely the number of model round-trips (many greps, one at a time, plus reading files). So the first speedup is batching the lookups into one command (`shipwright resolve`, `docs/no-stop-plan.md` T2), not an index. An index earns its place only for questions where the agent does not know the term to search for (concept-level questions, cross-repo route chains, "who owns this").

## 3. What others do about freshness (a subagent fetched these on 2026-11-13; [FACT] = stated by the source, [INFER] = inference)

- **Claude Code does not index.** [FACT, informal] Its creator said it "doesn't use RAG currently" and found agentic search out-performed it (https://news.ycombinator.com/item?id=43164253). [FACT, informal] On a podcast the early embedding index was dropped because it "drifts out of sync" and a stored index is a security exposure; cost is more latency and tokens (https://latent.space/p/claude-code/). [FACT] Anthropic describes a hybrid: CLAUDE.md up front, then glob and grep just in time, which "sidesteps stale indexing" (https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents). The evidence was mostly internal impressions, not formal benchmarks.
- **Cursor indexes, with change detection.** [FACT] A hash per file, folder hashes derived from children (a Merkle tree), and only differing branches are synced; changed files are re-chunked and embeddings cached by chunk content (https://cursor.com/blog/secure-codebase-indexing). Semantic search raised Q&A accuracy by 12.5% on average, with larger retention gains on repos of 1,000+ files (https://cursor.com/blog/semsearch). No token-saving number.
- **GitHub code search.** [FACT] Index sharded by git blob id, updated from push events, a commit invisible until fully processed (https://github.blog/engineering/the-technology-behind-githubs-new-code-search/).
- **Sourcegraph.** [FACT] Zoekt index of the default branch; repo-scoped searches are always up to date. Precise navigation is uploaded from CI; with only periodic or default-branch indexing, results hold only for unchanged lines within about 100 commits of an indexed commit, otherwise it falls back to search-based results and can give wrong lines (https://docs.sourcegraph.com/code_intelligence/explanations/precise_code_intelligence).
- **Aider.** [FACT] A tree-sitter repo map ranked by a dependency graph and trimmed to a small token budget (https://aider.chat/docs/repomap.html). [INFER] A thin derived map is cheap to rebuild.
- **Augment (vendor claim).** A per-developer live index so branch switches stay fresh; the remote index covers only the default branch (https://www.augmentcode.com/blog/a-real-time-index-for-your-codebase-secure-personal-scalable).
- **Stripe and Spotify.** [FACT] Stripe uses directory-scoped rule files and code search through Sourcegraph over MCP, no separate index described (https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents). Spotify supplies context up front in the prompt and exposes no code search to the agent (https://engineering.atspotify.com/2025/11/context-engineering-background-coding-agents-part-2); that suits fixed migration tasks and should not be generalized.
- **Not found:** a primary source for citations that are rechecked at use, or a vendor number comparing index versus plain grep latency. Treat those as design choices, not industry convention.

**The common answers to staleness** [INFER, from the sources above]: (1) don't index and read live; (2) pin the index to a commit and treat a mismatch as a miss; (3) invalidate by content hash (blob id) and update incrementally on push or merge; (4) keep the index a thin map that only says where to look, and read the live file before acting.

## 4. What Shipwright does today (Verified)

- No persistent index. `scripts/gitref.py` fetches `origin/main` for the default branch (`fetch_main`) and `Tree` reads files through `git grep` and `git show`; nothing is cached.
- `scripts/routemap.py` builds a cross-repo route map on demand (regex readers for FastAPI, .NET and Angular calls; every hop carries file:line). `trace routes --out FILE` can save it. I found no commit id stored in it, so a saved copy has no staleness check.
- `knowledge/` notes: each quote is verified against `origin/main` by `shipwright knowledge check`; a note is stale if a cited file changed after its `updated` date (`knowledge/README.md`).
- `agents/repo-mapper.md` writes a cited knowledge pack for one area of a repo (per its description).
- The frozen repo `~/Degreed/shipwright/src/shipwright/symbols.py` is a small stdlib symbol indexer (Python `ast` plus line patterns for TypeScript, JavaScript and C#) that can be ported.

## 5. Decision and design

**Decision.** Do the batching first (no-stop T2). Build an index only as a thin, commit-pinned locator for the three question types grep serves badly, and only after a baseline shows it pays. Never let an index answer replace a live read.

**Rule: the index finds, git verifies.** Every index entry carries `path`, `line` and the commit it was built at. Before any fact from the index is used, the agent reads the live line at the freshly fetched `origin/main` (one targeted `git grep` or `git show` on that path, not a repo-wide search). A mismatch discards the entry.

**What goes in (thin, deterministic, no model calls):** symbol declarations (ported from `symbols.py`), routes (from `routemap.py`), owners (`CODEOWNERS`), project and module map (`.csproj`, Nx `project.json`), test file locations. **What stays out:** file contents, embeddings, ticket text, anything from secret-shaped paths (reuse `guard.SECRET_PATH`).

**Layout.** `$SHIPWRIGHT_HOME/index/<repo>/` with `meta.json` `{repo, commit, built_at, tool_version, blobs: {path: oid}}`, `symbols.jsonl`, `routes.json`, `owners.json`. Directory mode 0700. Local only.

**Freshness.**
1. After `gitref.fetch_main`, compare `git rev-parse origin/main` with `meta.commit`.
2. Same commit: use it. Different: `git diff --name-status meta.commit origin/main` gives the changed paths; re-parse only those files (blob ids from `git ls-tree -r` make this a 0.1 s check). Time-box the update (default 5 s); if it exceeds the box, mark the index stale for this call and fall back to live search.
3. `meta.commit` not an ancestor of `origin/main` (history rewritten): full rebuild.
4. Distance over 100 commits (the Sourcegraph figure, configurable) with no update possible: treat as a miss.
5. Files that differ between a task worktree and `origin/main` (`git diff --name-only origin/main`) are excluded from index answers: the index describes main only, so feature work reads the live tree.

## 6. Tasks

Paths are relative to `plugins/shipwright/` unless they start with `tests/` or `docs/`. Effort S (under half a day), M (a day), L (several days).

### X1. Baseline benchmark and decision gate — S (do first)
- **Type:** script and test. New `scripts/bench_index.py`; no behavior change.
- **What:** for each repo, time (a) `git grep` for 10 representative terms (3 specific identifiers, 3 common words, 4 concept words from real past tickets), (b) the full `shipwright scout KEY` run on 3 real tickets, (c) the number of model turns a past triage run used for code lookup (read from `$SHIPWRIGHT_HOME/tasks/*/scratchpad.md` or run logs where present). Print a table.
- **Decision rule (proposal):** build X2-X5 for a repo only if its concept-word searches fail to find the right file in the first 20 hits for more than a third of the sample, or if lookup turns dominate run time. Otherwise skip the index for that repo.
- **Done when:** the table is in `docs/code-index-results.md` and the decision per repo is written down.

### X2. `shipwright resolve` batching (the main latency fix) — M
Specified in `docs/no-stop-plan.md` T2. It runs the code, history, notes and ticket lookups in one command, so one model turn replaces many. Verify its effect with X1's turn counts before and after.

### X3. `scripts/codeindex.py`, the thin map — L (only if X1 says yes)
- **Type:** new script, stdlib only. Functions: `build(repo)`, `update(repo, budget_s=5)`, `find(repo, term)`, `status(repo)`, `verify(entry)`.
- **Parts:** port `symbols.py` (copy into `scripts/`, keep the "map not compiler" caveat); call `routemap` extractors for routes; parse `CODEOWNERS` (last match wins, as GitHub does); read blob ids with `gitref.Tree` (`ls-tree -r`).
- **`find` output:** `path:line kind name  @<commit7>` per hit, plus a header `index commit X, main Y, N commits behind`.
- **`verify(entry)`:** `git show origin/main:PATH`, check the line at `entry.line` contains `entry.name`; return ok, moved (found within ±50 lines, report new line), or gone.
- **Tests:** `tests/test_codeindex.py` with a temp git repo: build, add a commit, `update` re-parses only changed files and equals a full rebuild (consistency test: for each of the last N fixture commits, incremental result equals full rebuild); a non-ancestor commit triggers a full rebuild; a changed file is excluded when it differs from main; secret-shaped paths are skipped; `verify` reports moved and gone.

### X4. CLI and wiring — M (with X3)
- `scripts/sw.py` `main`: `shipwright index build|update|find|status|verify [--repo NAME]`. `index find` always prints the freshness header.
- `scripts/investigate.py` `checkout` and `scripts/scout.py`: after the fetch they already do, call `update` best-effort inside the time box; never fail the command if the index fails.
- `shipwright resolve` (X2): query the index first to shortlist paths, then run the targeted verify; the output marks each hit `verified` or `index only (not trusted)`.

### X5. Skill and agent text — S (with X4)
- `skills/triage/SKILL.md` steps 2-3: "`shipwright resolve` first; use `shipwright index find` to locate, then read the live file; state a fact from the index only after reading its line."
- `agents/repo-mapper.md`: packs must cite `path:line@commit`; the mapper records the blob id of each cited file in the pack header.
- `skills/investigate/SKILL.md`: same rule.
- Add the sentence to the banned-wording test (`docs/no-stop-plan.md` T10) in reverse: fail if a skill says to trust an index entry without reading the live line.

### X6. Pack and note invalidation by blob id — M
- **Type:** script change to `scripts/knowledge.py` `check_note`, plus the pack header from X5.
- **What:** besides the quote check (already against `origin/main`), record each cited file's blob id at write time; `shipwright knowledge stale` lists notes and packs whose cited blob ids changed on main, with `git log --oneline OLD..main -- path` for each, so a person or the learning loop (W11) refreshes only those.
- **Why:** stronger than the current "changed after the `updated` date" rule, and cheap (one `ls-tree`).
- **Tests:** a note whose cited file changes becomes stale; unrelated commits do not.

### X7. Privacy and safety — S (with X3)
Local only under `$SHIPWRIGHT_HOME`, directory mode 0700; deterministic parsing, no model calls and no network; no embeddings and no file contents stored (Cursor's design keeps paths and contents off its servers for the same reason); skip `.env`-shaped and key-shaped paths using `guard.SECRET_PATH`; never index ticket text or customer data. Add a test that `meta.json` and the jsonl files contain no content lines beyond symbol names.

### X8. Rollout and measurement — S
Build the index for one repo (the largest, `Degreed`, if X1 supports it). Run the six no-stop eval scenarios (`docs/no-stop-plan.md` T11) plus 5 recent tickets with and without the index; record turns, wall time, number of stale answers (an index entry that failed `verify`), and wrong answers. Success target (a proposal): zero stale answers reach a final report, and lookup turns drop by at least a third. If not, keep batching only and delete X3-X4.

## 7. Risks and open questions

- **The index may not pay.** X1 exists to find that out before building it.
- **Stale or wrong entries.** Mitigated by commit pinning, blob-id invalidation, verify-at-use, and excluding changed files; the metric in X8 is stale answers reaching a report.
- **Semantic questions.** A regex symbol map cannot find "where do we handle consent" by meaning. If X1 shows that is the real gap, the answer is the cited knowledge packs (X6), refreshed by blob id, not embeddings.
- **Embeddings are out of scope.** They add a model call, storage of derived code, and a data-handling question for security. Revisit only with the data classification from W7.
