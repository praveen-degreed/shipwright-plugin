# Shipwright driver

A thin, stdlib-only program that runs the `shipwright:chief` agent headless, stops at checkpoints, and resumes when a named
human answers. It holds no engineering logic; phases, hooks and checks live in `plugins/shipwright`.

```
python3 driver/swdriver.py start "Ticket PD-1 (feature): ..." --cwd ~/Degreed/shipwright-workspace --max-budget-usd 5
python3 driver/swdriver.py list
python3 driver/swdriver.py answer RUN_ID --by "Your Name" --text "your words, recorded verbatim"
python3 driver/swdriver.py watch --once     # flags runs whose process died or went silent
python3 driver/swdriver.py stop RUN_ID
```

- Each run is a folder under `~/.shipwright/runs/<id>/`: `meta.json`, `raw.jsonl` (untouched CLI output), `events.jsonl`
  (unknown input kept), `stderr.log`, `answers.jsonl` (verbatim, with who and when), `checkpoints/`.
- Limits per run: `--max-budget-usd` (default 10), `--max-turns` (80), `--timeout-min` (45).
- Notifications fire on status changes only. They go to `notifications.log` and, if `SHIPWRIGHT_NOTIFY_CMD` is set, to that
  command on stdin (a Slack or Jira poster plugs in there).
- `SHIPWRIGHT_APPROVERS="Name1,Name2"` limits who may answer a checkpoint.
- Not yet: Slack/Jira listeners (they would call `start` and `answer`), always-on hosting, per-run sandbox.
