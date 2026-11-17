# Hot context (keep to about a dozen lines)
- Read `index.md`, then only the notes for the areas the ticket touches. Do not read notes for questions unrelated to Degreed code.
- Bugs are mostly recent changes: look at git history of the cited code before theorising.
- A value missing downstream may simply never be passed: check what the caller already has and what the other side declares.
- Building Degreed locally needs the GitHub Packages token from `~/.zshrc`: see `env/build-degreed-locally.md`.
- A Maestro ticket: start with `maestro/who-owns-maestro-code.md`, then the `maestro/` notes for the layer it touches (frontend-, dotnet-, python-). A Maestro change usually crosses all three repos.
