# The three-designer experiment: how to run it

The protocol is `v6/docs/EXPERIMENT.md`. This folder is the machinery. Frozen on 2026-12-19, before any agent run.

## What is here

| File | What it is |
|---|---|
| `sentences.json` | The 21 mission sentences, shuffled, with neutral ids (s01 to s21). Nothing in it says which satellite a sentence came from. |
| `key.json` | Which satellite each id is, and which set: 7 tuned, 2 held out on 2026-12-01, 12 held out on 2026-12-19. **The agents must never see this.** |
| `prompts/arm_b.md`, `prompts/arm_c.md` | The exact words given to the agent with tools and the agent alone. |
| `blind_copy.py` | Makes a copy of the repository with no history, no flown data, no results and no document that names a satellite, then searches the copy for every satellite's name. |
| `arm_a.py` | Designer A, the fixed picker. Already run: `runs/A/`. |
| `score.py` | Scores every `runs/<designer>/<id>/run<n>/parts.json` with one set of checks. Writes `scores.csv` and `scores.json`. |

## Done so far

- Designer A is run and scored for all 21 sentences (`runs/A`, `scores.csv`). The app gives the same parts on every
  run, so A needs one run per sentence.
- Check on the scorer: scoring A's saved part lists gives the same mass as the app's own run for all 21 sentences.
- Check on blindness: `blind_copy.py` reports 0 places that still name a satellite, and the copy designs a satellite.
- A leak found and closed the same evening: the copy had included the project site drafts (`v6/project-site`), whose
  figures name the satellites and show their flown masses. Text search cannot see inside a picture. The folder is now
  left out. Before the agents run, list every image and video in the copy and look at each one.
- Layout and the structure check were run for A on all 21 sentences: `v6/experiments/2026-12-19/flown_layouts/`.

## Still to do: designers B and C

These need agent sessions that do not know what flew. **Do not run them in a Claude account or chat that has seen
this project's flown data.** The cleanest way is the API, or a new account, with web search off and memory off.

1. `python v6/experiments/three_designers/blind_copy.py <folder>`. It must end with "0 places still name a satellite".
2. In that folder, start the T2S MCP server. For designer C, allow only `list_catalog`.
3. For each sentence in `sentences.json`, three times per designer, start a **new** session, give it the prompt with
   the sentence filled in, and save what it writes to `runs/B/<id>/run<n>/` or `runs/C/<id>/run<n>/`. Add
   `"sentence_id"`, `"designer"` and `"run"` to its `parts.json`. Keep the session log beside it.
4. Copy `runs/B` and `runs/C` back into this folder in the real repository and run `score.py`.
5. Have a second person run `score.py` on the same files and confirm `scores.csv` is identical.

That is 21 sentences x 3 runs x 2 designers = 126 agent sessions.

## Rules

- No prompt changes after the first agent run. If a prompt is wrong, fix it, delete every run, and start again.
- Report every sentence and every run, including where A wins.
- Report the three sets separately. A's rules were tuned on the 7, which favours A there.
- A part list with no payload gets the app's own payload for that sentence, the same for every designer. The catalog
  has no radiometers or spectrometers, so on most sentences the payload is not what is being compared.

## What is measured

Per run: mass against flown, average load against flown, battery against flown, attitude hardware class, propulsion
and deployable panels the same as flown, and the number of failing checks. Layout (certified, volume used) is not in
`score.py` because packing takes minutes per run: add it with `t2s4 design "<sentence>" --parts <file>` for the final
table if time allows.
