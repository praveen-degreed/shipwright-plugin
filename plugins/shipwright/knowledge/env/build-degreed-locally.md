---
title: Building and testing Degreed locally on macOS
sources: Degreed:CLAUDE.md, told by praveen-degreed, 2026-11-09
updated: 2026-11-09
---
Build `trunk/Degreed.Mac.slnf` with the `dotnet` CLI. `dotnet restore` pulls packages from GitHub Packages and fails with NU1301 unless `NODE_AUTH_TOKEN` is valid: it is exported in `~/.zshrc`, so run commands through a shell that has sourced it (`zsh -c 'source ~/.zshrc; ...'`). The .NET SDK is at `~/.dotnet` (not on PATH by default; set `PATH` and `DOTNET_ROOT`). Never print or store the token. Shared Dev/Staging databases need the person's own sign-in.
> "On macOS/Linux build `trunk/Degreed.Mac.slnf`" - Degreed:CLAUDE.md
