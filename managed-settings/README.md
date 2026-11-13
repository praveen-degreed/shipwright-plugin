# Managed settings pack (force-enable Shipwright for a team)

Managed settings sit above every other settings level: user, project, local and `--settings` values cannot override them. This pack makes the plugin and its hooks non-optional and adds a
second layer of deny rules. Keys below were confirmed against the Claude Code docs on 2026-11-05 (managed settings, plugin org controls, permissions, hooks pages at code.claude.com/docs). The
template is `managed-settings.example.json`; **replace `YOUR-ORG/shipwright-plugin` with the repo the marketplace really lives in.** Today it is a private repo under a personal account: it must
move to the Degreed GitHub organisation first, and every user needs git read access to it.

## What each key does
| Key | Effect |
|---|---|
| `extraKnownMarketplaces` | Registers the `degreed-harness` marketplace for everyone (`autoUpdate` pulls new versions) |
| `enabledPlugins: {"shipwright@degreed-harness": true}` | Force-enables the plugin; users cannot disable it at their own level |
| `strictKnownMarketplaces` | Only these marketplace sources may be added. `[]` would block every source, including the official one. The registered marketplace must also match this list |
| `allowManagedHooksOnly: true` | Blocks user, project and local hooks and plugin hooks, **except** plugins force-enabled in `enabledPlugins`: Shipwright's own hooks (guard, scope, finish gate, hints) keep running, and nobody can add a hook that overrides them |
| `permissions.disableBypassPermissionsMode: "disable"` | Removes the bypass-permissions mode |
| `permissions.deny` | Evaluated before any allow rule; a managed deny cannot be overridden by `--allowedTools`. Duplicates the guard hook's most important blocks (merge, close, ready, force push, `.env`) |

## Where the file goes
- macOS: `/Library/Application Support/ClaudeCode/managed-settings.json`
- Linux and WSL: `/etc/claude-code/managed-settings.json`
- Windows: `C:\Program Files\ClaudeCode\managed-settings.json` (the older `C:\ProgramData\ClaudeCode\` path is not read)
- Split across teams: `managed-settings.d/*.json` in the same folder, merged alphabetically after the base file.
- Without file distribution: macOS MDM (profile domain `com.anthropic.claudecode`), Windows registry (`HKLM\SOFTWARE\Policies\ClaudeCode`, value `Settings`), or server-managed settings in the claude.ai Organization settings (Owner role).
- When several managed sources exist the highest wins by default (remote, MDM, files, user registry); `managedSourcesBehavior: "merge"` (v2.1.242+) combines them.

## Verify it took effect
Open Claude Code and run `/status` (the settings sources line should mention managed settings) and `claude doctor`. Then in a test repo try `claude --plugin-dir` with a different plugin, try to disable Shipwright in your own
user settings, and try `gh pr merge`: each should be refused.

## Things to know before rolling it out (caveats the docs state or leave open)
- **`command`-source plugins** are disabled under `allowManagedHooksOnly` unless `disableCommandPluginSources` is `false` (v2.1.229+). Shipwright is loaded from a GitHub marketplace by relative path, which should not be a `command` source,
  but that was **not confirmed**: test on one machine first.
- **Deny rules match command text.** They do not match the same program by path (`/usr/bin/curl`) or inside `sh -c`. That is why the guard hook inspects commands more broadly; neither layer is a sandbox.
- **Read denies cover the built-in tools and common shell readers** (`cat`, `head`, `tail`, `sed`) but not `grep -r` from that directory or scripts that open the file themselves.
- **Optional stricter keys, not in the template** (each has side effects): `allowManagedPermissionRulesOnly` (ignores users' own allow, ask and deny rules and `--allowedTools`, so people get more prompts), `disableSideloadFlags`
  (rejects `--plugin-dir`, which the plugin's developers use, v2.1.193+), `strictPluginOnlyCustomization` (blocks skills, agents, hooks and MCP servers that are not from plugins), `blockedMarketplaces`.
- **Version needs:** the owner wildcard in `strictKnownMarketplaces` needs v2.1.223; `allowedMarketplaces` and `additionalMarketplaces` aliases need v2.1.232. Pin a minimum Claude Code version for the team.
- **Not confirmed in the docs:** whether `disableBypassPermissionsMode` accepts a boolean (the docs only show `"disable"`), whether `disableAllHooks` affects plugin hooks, and the version that introduced `allowManagedHooksOnly`.
- Hooks run with the user's rights and are not sandboxed. Managed settings stop people switching Shipwright off; they do not make an agent safe by themselves.

## Rollout order
1. Move the marketplace repo into the organisation and give the team read access.
2. Install the template on one machine, run the verification above, and fix the `command`-source question.
3. Roll out to a pilot group, watch for added prompts and blocked work for a week.
4. Only then consider the stricter optional keys.


## Sandbox and GitHub-side controls (W1, added 2026-11-13)

A fetch of the Claude Code settings reference on 2026-11-13 confirmed these keys (names exact; version gates in the docs; **not tested on a machine here**):
- Sandbox, any file (a repository cannot widen several of them): `sandbox.enabled`, `sandbox.failIfUnavailable`, `sandbox.allowUnsandboxedCommands` (`false` stops the `dangerouslyDisableSandbox` retry and, from managed settings, makes the sandbox admin-required; needs v2.1.285 to hold against a project `true`), `sandbox.excludedCommands`, `sandbox.filesystem.denyRead|allowRead|denyWrite|allowWrite`.
- Credentials: `sandbox.credentials.files` (entries `{"path", "mode": "deny"|"mask"}`) and `sandbox.credentials.envVars` (entries `{"name", "mode": "deny"|"mask"}`; `deny` wins when both appear). `mask` needs v2.1.221 or later.
- Network: `sandbox.network.allowedDomains`, `deniedDomains`, `strictAllowlist` (user or managed only, v2.1.219), `allowManagedDomainsOnly` (managed only).
- Managed-only: `allowManagedPermissionRulesOnly`, `allowManagedHooksOnly`, `allowManagedMcpServersOnly`, `strictPluginOnlyCustomization`, `sandbox.filesystem.allowManagedReadPathsOnly`, `sandbox.network.allowManagedDomainsOnly`.
- Permission rules: the documented Bash form is a space and a star, for example `Bash(git push *)`; the older colon form (`Bash(git push:*)`) was not found in the pages read, so the template now uses the space form. `permissions.defaultMode` has a `dontAsk` mode (it denies anything that would otherwise prompt). `hooks` `onFailure` was **not found** in the settings reference.

**`managed-settings.sandbox.example.json` is a starting point, not a drop-in.** It turns the sandbox on, refuses to start without it, disables the unsandboxed retry, denies reading the usual credential folders, and allows only listed network hosts. Before using it:
1. Replace `YOUR-JIRA-HOST` and add every host the work needs (the Anthropic API is Claude Code's own; package registries, the Degreed hosts, Datadog if used). A missing host looks like a failing command.
2. **The plugin's own commands need tokens.** `shipwright triage start` reads `JIRA_API_TOKEN` and `gh pr create` uses the GitHub login, both inside the sandbox. Denying those variables or `~/.config/gh` breaks them, and moving `gh` or `jira` into `sandbox.excludedCommands` runs them with full access (and an excluded command can read what it likes). This is the real design decision of W1; the template does not make it for you.
3. Try it on one machine with a throwaway repo, run a bug through, and note every blocked command before rolling it out.

**What no Claude Code setting does: protect branches and merges.** The docs describe nothing for push and merge semantics. The one control the agent cannot reach is GitHub. Checklist for someone with admin rights on each repo (fe-workspace, Degreed, degreed-coach-builder, degreed-assistant); none of this was done by the plugin:
- A ruleset or branch protection on `main` and `release/*` requiring a pull request, at least one approving review from someone other than the pusher, code-owner review, and passing status checks (name the real jobs, not an always-green placeholder), with force pushes and deletion blocked and no bypass for the agent's identity.
- A separate GitHub identity or app for agent work that can push a branch and open a draft PR in one repo and cannot approve, merge, change settings or delete (the `dg-loop` agent-identity ticket PD-136570 is the same need).
- A fine-grained token scoped to the repos and permissions above, kept out of the agent's reach.
- Workflows on agent PRs wait for a person to approve the run, and pull-request review bots do not rewrite the PR description (see `docs/improvement-plan.md`).
