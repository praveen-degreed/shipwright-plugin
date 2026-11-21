---
name: figma-verify
description: Verify that a running UI matches its Figma design by measuring computed styles against Figma values within a stated tolerance. Use for UI changes whose ticket has a Figma link.
---

# Figma verify

"Matches the design" is made measurable: numbers and colours from Figma against numbers and colours the browser computed, per component and property, within a tolerance you state.
A literal 100% by screenshot is not achievable (fonts and anti-aliasing differ between machines), and this skill does not claim it.

1. **Record the design:** `shipwright task figma --url <figma link>`. Until a design check passes, a UI task with a Figma link cannot finish.
2. **The tolerance is asked in the one question round** (`shipwright ask open`, before any work; default: 1px for sizes and spacing, colour exact) and written in the plan.
3. **Run the `design-verifier` agent** (it uses the Figma MCP read tools: design context, variables, screenshots; and the browser session on the saved sign-in) against the local stack or the served branch, never staging.
4. **Fix mismatches** through the implementer: use the design's tokens and Apollo components rather than hard-coded values, then run the `design-verifier` again until its report has zero mismatches.
5. **Recording is the agent's job:** `design-verifier` runs `shipwright design-compare` and `shipwright task design-check`; this skill does not run or record them a second time. A difference the person accepted in the question round is recorded in their words in the hand-off; any other difference is fixed.

Limits to state in the hand-off: the Figma plan's rate limit can cap how many MCP calls are possible; fonts and rendering differ across machines; interactive states and animations need their own checks.
