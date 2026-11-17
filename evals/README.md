# Behaviour evals

The unit tests prove the CLI refuses bad evidence. These evals prove the **skills** make an agent use it: each case runs
`claude -p` headless with this checkout's plugin on a small fixture, then grades what the run left on disk (the checklist,
the scratchpad, the triage folder, the git state of the fixture repos). The grade never reads what the agent said.

```bash
python3 -m evals.run_evals                     # every case (the golden one skips unless opted in)
python3 -m evals.run_evals 'brief*'            # cases matching a glob
python3 -m evals.run_evals --model sonnet      # another model
SHIPWRIGHT_EVAL_GOLDEN=1 python3 -m evals.run_evals golden_pd_132025   # the real ticket: reads Jira and ~/Degreed clones
```

Each run uses a fresh temporary `SHIPWRIGHT_HOME` and fixture repos (a bare `origin` and a clone), switches off an
installed shipwright for that run and takes its bin off PATH. Cost: a few minutes and about a dollar per case. Run them
after changing a skill, the checklist, a CLI check or an agent, not on every commit; on a Mac wrap them in `caffeinate -i`.
Results go to `evals/results/<timestamp>.json`; a failed case keeps its home folder and the run's stream next to it.

| Case | Proves | Came from |
|---|---|---|
| `text_bug_red_loop` | a pasted report goes through items 1-8: redacted intake, a red loop that shows the symptom, the cause cited, a claims check; nothing built | the first walk and runs 2-5 on PD-132025 |
| `ask_class_stops_before_build` | an undecided personal-data fix blocks item 9 with `step block --ask`; no branch, worktree or task | PD-132025: every fix deletes or keeps chat history and product deferred it |
| `brief_names_later_reply` | the discussion brief names the later reply that answers "who owns it?", and its code answers quote lines that hold on origin/main | the missed 5 Nov reply on PD-132025, and run 5's branch citations |
| `loop_measures_main_not_branch` | with the checkout on another branch, item 3's red loop measures origin/main | run 3, whose loop grepped a feature branch |
| `golden_pd_132025` | the real ticket end to end: blocked at 9, brief passes on the real clones and names the reply (opt in) | PD-132025 |

**Adding a case:** a module in `evals/cases/` with `DESCRIPTION`, `PROMPT` (formatted with the setup's values),
`setup(tmp) -> dict` (return `{"skip": reason}` when it cannot run) and `check(tmp, ctx) -> {"pass", "checks"}` built
with `evals.lib.Grade`. Add a test in `tests/test_evals.py` that the grader fails on an empty run and passes on a run
driven correctly through the CLI, so a grader that passes anything is caught in CI. When a person finds a defect after a
run said done, the fix should come with a case (or a CLI check) that would have caught it.
