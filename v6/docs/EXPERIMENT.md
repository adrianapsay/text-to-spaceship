# The three-designer test

The question: does an agent that designs with the toolboxes produce a better satellite than the app's own fixed
picker, and than an agent with no toolboxes? "Better" is measured against satellites that flew.

Not run yet. This is the protocol, so that whoever runs it does not tune it to the result.

## The three designers

| | Who chooses the parts | What it may use |
|---|---|---|
| A. Fixed | the app (`t2s4 design "<sentence>"`) | everything, no judgement |
| B. Agent with toolboxes | a fresh Claude session, prompt `design_as_the_designer` | every t2s tool, `v6/docs/DESIGNER.md` |
| C. Agent alone | a fresh Claude session, the same sentence | `list_catalog` only, no checks |

B and C must be fresh sessions that have not seen this repository's notes on the flown satellites
(`v6/reference/flown.json`, `v6/docs/FLOWN.md`), or the test is not blind. Do not name the satellite in the prompt.

## The missions

The nine sentences in `v6/reference/flown.json`. Each says what a customer would know: purpose, size, orbit,
payload power or mass where the source gives it. Three runs per designer per sentence (agents vary run to run).

## What is scored

Every design goes through the same last step, `t2s4 design "<sentence>" --parts <its list>`, so one set of
checks judges all three.

| Measure | From | Better is |
|---|---|---|
| Layout certified | the certifier | yes |
| Checks that fail | the page's count | fewer |
| Checks with no data | the page's count | fewer (a part with published data was chosen) |
| Mass against flown | `mass_kg` in flown.json | ratio nearer 1 |
| Average load against flown | `load_avg_w` | ratio nearer 1 |
| Attitude hardware class | `attitude` | same class |
| Volume used | layout fill | reported, not ranked |
| Tool calls and wall time | the session log | reported |

Report the spread over the three runs, not the best run. Report every sentence, including the ones where the
fixed picker wins.

## What would count as an answer

- B beats A on most measures on most sentences: the agent should be the designer.
- B equals A: the toolboxes carry the result and the fixed picker is enough.
- C equals B: the checks do not change what the agent builds, and the loop needs rethinking.

## Known limits

- Nine satellites, all CubeSats that worked. No failures, no larger satellites.
- The app's default payload size was set after looking at four of these nine. Mass ratios for sentences that
  give no payload mass are not an independent test.
- One tuning run exists: on 2026-12-10 Claude, knowing what MinXSS flew, chose its parts by hand. That run is not
  part of this test.
