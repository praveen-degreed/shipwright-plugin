# Shipwright driver

A thin, stdlib-only program that runs the `shipwright:chief` agent headless, stops at checkpoints, and resumes when a named
human answers. It holds no engineering logic; phases, hooks and checks live in `plugins/shipwright`.

```
shipwright-driver start "Ticket PD-1 (feature): ..." --cwd ~/Degreed/shipwright-workspace --max-budget-usd 5
shipwright-driver list
shipwright-driver answer RUN_ID --text "what you decided"      # --by NAME is optional (the current user is used)
shipwright-driver resume RUN_ID    # continue a run that failed, timed out or was stopped (same session; records no human words)
shipwright-driver watch --once     # flags runs whose process died or went silent
shipwright-driver stop RUN_ID
```

- Each run is a folder under `~/.shipwright/runs/<id>/`: `meta.json`, `raw.jsonl` (untouched CLI output), `events.jsonl`
  (unknown input kept), `stderr.log`, `answers.jsonl` (verbatim, with who and when), `checkpoints/`.
- Limits per run: `--max-budget-usd` (default 10), `--max-turns` (80), `--timeout-min` (45).
- Notifications fire on status changes only. They go to `notifications.log` and, if `SHIPWRIGHT_NOTIFY_CMD` is set, to that
  command on stdin (a Slack or Jira poster plugs in there).
- `SHIPWRIGHT_APPROVERS="Name1,Name2"` limits who may answer a checkpoint.
## Slack bridge (`driver/slack_bridge.py`)
Create the app from `slack-app-manifest.yaml` (in this folder) (api.slack.com/apps, Create New App, From a manifest), install it to the
workspace, invite the bot to one test channel (`/invite @Shipwright`), and copy the Bot User OAuth Token (starts `xoxb-`).
Polls the Slack Web API (no websocket, no public URL). Needs a bot token you create (`chat:write`, `channels:history`; add
`groups:history` for a private channel) and these environment variables:
`SLACK_BOT_TOKEN`, `SHIPWRIGHT_SLACK_CHANNEL`, `SHIPWRIGHT_SLACK_APPROVERS="U123=Praveen,U456=Madhuri"`, `SHIPWRIGHT_SLACK_CWD`.
```
export SHIPWRIGHT_NOTIFY_CMD="shipwright-driver slack notify"   # status changes go to the run's thread
shipwright-driver slack poll loop --every 15
```
- An approver's message starting with `ship ` starts a run; that message becomes the run's thread.
- The checkpoint is posted in the thread. Only an approver's reply posted AFTER it counts as the answer, recorded verbatim under their name.
- Fails closed: no approvers, no token or no channel means it does nothing. Other users, bots and older messages never answer or start anything.
- Not tested against real Slack yet (the tests use a fake Slack API).

## Jira listener (`driver/jira_listener.py`)
Uses the Jira CLI you already have (no extra token). Environment: `SHIPWRIGHT_JIRA_APPROVERS="Display Name=Short,..."`, `SHIPWRIGHT_JIRA_PROJECT`, optional `SHIPWRIGHT_JIRA_LABEL` (default `shipwright`), `SHIPWRIGHT_JIRA_CWD`.
```
export SHIPWRIGHT_NOTIFY_CMD="shipwright-driver jira notify"
shipwright-driver jira poll loop --every 60
```
- An open ticket with the label whose reporter or assignee is an approver starts a run; the bridge comments `[shipwright <run>] Started`.
- A checkpoint is posted as a comment starting `[shipwright <run>]`. Only an approver's comment created after it, and not starting with `[shipwright`, counts as the answer, recorded verbatim under their short name.
- Fails closed: no approvers or no project means it does nothing. Tested against a fake Jira CLI only.

- Not yet: an always-on host, per-run sandbox, scoped tokens (they would call `start` and `answer`), always-on hosting, per-run sandbox.
