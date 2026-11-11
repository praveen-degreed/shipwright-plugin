# Bug proposal and solution proposal

Read by the `investigate` skill when the ticket is a bug, before you write the proposal. Same rules as the skill: read-only, nothing implemented, every citation checked.

## The proposal (one JSON file, checked by `shipwright proposal check FILE`)
```
{"ticket":"PD-1","summary":"...",
 "findings":[{"text":"...","how_sure":1-5,"evidence":[{"repo":"R","path":"p","line":1,"quote":"exact words of that line"}]}],
 "repos_considered":[{"name":"Degreed|fe-workspace|degreed-coach-builder|degreed-assistant","status":"read|not_read","note":"why it is or is not on the request path"}],
 "evidence_sources":[{"name":"code|git history|release or deploy|observability logs|production data|route trace","status":"checked|not_checked","note":"why / what was tried"}],
 "dates":[{"what":"...","date":"YYYY-MM-DD","kind":"commit|release|deploy|ticket","evidence":"required for deploy"}],
 "bug":{"what":"...","cause":"...","confidence":"high|medium|low","decision":{"next":"fix|reproduce","why":"...","reproduce":{"steps":["exact request or screen, user, data"],"expect":"what you see if the cause is right, and what refutes it"}},"where":[{"repo":"R","path":"p","line":1,"role":"..."}],
        "origin":{"repo":"R","path":"p","line":1,"why":"the first place the wrong value/state is produced, and why nothing earlier is wrong"},
        "liveness":[{"path":"p","status":"alive|legacy|unreachable|unknown","static":"callers, route, screen, flag (cited)","runtime":"traffic per environment and window, or why not checked","note":"needed when legacy or unreachable"}],
        "competing_explanations":["..."],"regression":{"is_regression":"true|false","commit":"abc","previous_behaviour":"...","intent":"what that commit was meant to fix (its message)","checked":"if false: the recent history examined and why none of it explains the bug"},"impact":"..."},
 "failure_modes":[{"text":"...","status":"confirmed|possible|ruled_out","evidence":[...]}],"failure_scan_note":"if none: what was scanned",
 "solution":{"options":[{"name":"...","summary":"...","where":[...],"trade_offs":"...","risks":"...","first_test":"the failing test to start from","layer":"origin|upstream|downstream|guard|data","why_layer":"needed if the layer is not origin: file:line","restores_previous":true,"restores":"re-applies <what> from commit <hash> (the earlier code)","reintroduces":"how this avoids bringing back what that commit was meant to fix","why_not":"required on every option that is not the recommended one"}],
             "recommended":"name","why":"...","decisions_for_human":["pricing, scope, rollout..."]},
 "open_items":[{"question":"...","needs":"who or what","tried":["what you looked up first"]}]}
```
Root cause and fix location: trace the wrong value back to the first place it is produced (the code that calculates it), name it as `bug.origin`, and fix THERE. A fix downstream, a guard, a clamp or a data patch hides the fault; recommend one only when you can cite file:line showing the origin cannot change or the state is legitimate.

The checker enforces:
- every citation exists, and a `quote` on it is found near the cited line;
- the origin is named; every option declares its layer, and the recommended one is at the origin unless cited;
- at least two options, each with trade-offs, risks and a first test; every option you do not recommend says `why_not`;
- for a regression: one option restores the previous behaviour, and its `restores` text names the earlier commit it re-applies (a new mechanism is not a restore); recommending anything but the restore option needs a file:line citation of what restoring would break (prefer putting known-good behaviour back unless you can point at the evidence);
- a failure-mode scan is present;
- all six evidence sources are named (including the route trace), and all four code repos are in `repos_considered`, read or not with a reason;
- dates carry their kind; an open item says what was tried.

On a finding's evidence, give `quote` (the exact words of the cited line) whenever the finding rests on what that line says. The checker verifies the quote appears within three lines of `line`: a quote that is not there means the citation is wrong, so re-read the file and fix the finding. Findings without a quote are still accepted, but a quote is the only check that a line says what you claim.

