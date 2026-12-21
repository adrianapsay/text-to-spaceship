# Agent pilot: an AI as the designer, tried before the real experiment

Night of 2026-12-20. The plan (V7-OPEN.md, item 3) is an AI agent as the designer, with the app's checks as the judge.
This is the first time a model actually sat in that seat. It is a pilot: it tests the loop, the prompts and the scoring,
so that the registered three-designer experiment does not fail on something avoidable.

**Who the agent was.** Claude (Fable 5.2), driving the tools from a command line in the same chat that built this
project. It is a stand-in. Results say how the loop behaves, not how good a given model is.

**Nothing in the app was changed.** No packer, solver, check or reader was touched. Everything here is new files in
`v6/experiments/agent_pilot/` and `v6/experiments/agent_pilot_flown/`.

## The four designers

| | Who chooses the parts | What it can see |
|---|---|---|
| A | The fixed picker, today's app | Everything |
| B | The AI, starting from A's draft | The draft, the catalogue list, and the checks' answer after every change |
| C | The AI alone | The catalogue list only (name, mass, size) |
| D | Nobody: a frame and nothing else | Nothing. Not a designer; a test of the judge |

## Two sets of sentences

1. **Eight new sentences** (`sentences.json`), written tonight, with no flown satellite behind them. Scored by the
   app's checks only.
2. **The 21 experiment sentences** (`../agent_pilot_flown/`), scored against what flew. **Not blind and not the
   registered experiment.** The protocol forbids running B and C in a chat that has seen the flown data; Daniel
   waived that for a pilot. The registered runs in `three_designers/` are untouched and still to do.

C was written for every sentence before B saw any draft or check for that set. One run per sentence, not three.

## Results

![failing checks](figures/failing_checks_by_designer.png)

| | A fixed picker | B AI with checks | C AI alone | D frame only |
|---|---|---|---|---|
| Failing checks, 8 new sentences | 4 | 1 | 12 | 8 |
| Lists with no failing check, of 8 | 5 | 7 | 4 | 2 |
| Failing checks, 21 flown sentences | 11 | 8 | 26 | 27 |
| Lists with no failing check, of 21 | 15 | 14 | 7 | 1 |
| Essentials missing, all 29 | 0 | 1 | 0 | 203 of 203 |

Against what flew (21 sentences, not blind):

![agreement with flown](figures/agreement_with_flown.png)

| | A | B | C |
|---|---|---|---|
| Mass, median of ours / flown (19 satellites) | 0.79 | 0.74 | 0.85 |
| Attitude hardware same class as flown | 5 of 17 | 8 of 17 | 12 of 17 |
| Deployable panels same as flown | 11 of 15 | 11 of 15 | 14 of 15 |
| Propulsion same as flown | 8 of 9 | 9 of 9 | 9 of 9 |

## What this found

### 1. The judge can be gamed by leaving parts out

A frame with nothing in it, no power, no radio, no computer, no attitude control, fails **no check at all** on two of
the eight new sentences, and never more than two. Across the 21 flown sentences it fails 27 checks; the AI's
complete designs (C) fail 26. During B's work a design with its attitude control removed passed every check.

The registered experiment scores designers by "the number of failing checks". As it stands, the winning move is to
delete parts. **Before any agent run, the score needs a completeness count** (`essentials.py` here is a first one:
computer, power board, battery, panels, radio, antenna, attitude control). This is the most useful result of the night.

### 2. The checks cannot see whether the design does the mission

Sentences where the draft passed every check and would not work:

- A **laser downlink** flown on sun sensors alone, with pointing assumed at 10 degrees.
- A **magnetometer** next to three spinning wheels.
- A **0.5 arcsecond** telescope on a unit that cannot hold that; no check compares pointing asked with pointing given.
- "**As cheaply as possible**" answered with a star-tracker unit, an X-band link and a professional imager.
- "**A powerful on-board computer**" answered with the smallest board in the catalogue.
- "**Cold gas**" and "**electric thruster**" both answered with the same water thruster.

B fixed these on judgement. The check count did not move, or got worse. Making the computer powerful, which is the
whole point of that mission, added four interface failures, so B put the small one back.

### 3. The frozen prompt contradicts itself

`three_designers/prompts/arm_b.md` says to ask "whether the draft's part is what a team would fly", then says "keep a
change only if its own check improves and no other check gets worse". Every fix in finding 2 breaks the second rule.
An agent that obeys it keeps the wrong part. The prompt should be fixed before the first registered run, since it
cannot be changed after.

### 4. The AI alone fails on what the catalogue tool hides

![kinds of failure](figures/kinds_of_failure.png)

`list_catalog` shows a part's name, mass and size. It does not show capacity, power, voltage rails, data
interfaces, pixel size or price, though the app holds them. C's failures are mostly interface mismatches (15) and
downlink shortfalls (9): things it could not look up. The fixed picker and B have none of the first kind. This is
a fair reading of "the tools help", but it is also a tool gap: an agent given the published fields would likely
avoid most of these without any check.

### 5. Alone, the AI's hardware was closer to what flew

C matched the flown attitude hardware on 12 of 17 satellites; the fixed picker on 5, and B, which starts from the
picker's draft, on 8. C's mass was also nearer. **This may be memory, not skill.** The model had seen the flown data
in this chat and recognises several missions from the sentence alone. It is a hypothesis for the blind experiment,
nothing more. It does show that starting B from A's draft anchors it to A's choices.

### 6. A blind copy does not blind a model

The blind copy removes satellite names from the repository. But the sentences themselves ("three X-ray detectors,
halo of our galaxy, deployed from the ISS") identify well-known missions to any large model, from training. The
experiment's write-up has to say this, and could ask each agent afterwards whether it recognised the mission.

### 7. There is no quick way for an agent to check its own part list

- `check_design` refused the app's own draft on the 12U sentence: the draft's imager has no published size.
- `start_run` and `start_design` pack layouts, minutes per try.

`step.py` therefore calls the function `start_design` uses on a designer's parts, with nothing packed (about 30 s).
A `check_parts` tool that does this would make an agent loop practical.

### 8. Smaller things, each one line to fix or decide

- `read_sentence` labels parts "Chosen by you" that nobody chose.
- The reader missed: "3 m colour pictures" (said no pixel size was given), "for three years", "two year mission",
  "ocean colour" (generic science, empty placeholder, though the catalogue has multispectral imagers), "sounds the
  atmosphere" and "imaging polarimeter" (no mission read at all), "8 W" for the occultation receiver.
- For city pictures with no pixel size, the reader assumes 3 m, which then fails the optics check in thermal infrared.
- The scorer replaces any placeholder payload with the app's own, so an agent cannot correct a payload's mass or power.
- One computer slot: a mission that flies a second computer as its payload cannot be written down.
- Swapping a thruster for an electric one does not change the average load.
- Adding wheels made a satellite fail the re-entry rule: more mass, longer in orbit.
- A larger antenna (8x8 patch) did not fix a downlink that a smaller one (4x4) did; the answer does not say why.
- The brief from `read_sentence` drops the bus radio when the payload is the same radio (new sentence p03).

## What to do with this

1. Add completeness to the experiment's score, and decide how it combines with failing checks.
2. Fix rule 3 in `arm_b.md`.
3. Decide whether `list_catalog` should show the published fields. It changes what designer C means.
4. Add a quick `check_parts` tool.
5. Then run the registered experiment with a model that has not seen the flown data.

## Files

| File | What it is |
|---|---|
| `tool.py` | One logged tool call from a command line; a session marked `only_catalog` may call `list_catalog` only |
| `step.py` | One round of B's loop: apply changes, check, log the reason |
| `arm_a.py`, `score.py`, `essentials.py` | The fixed picker on the new sentences, the scorer, the completeness count |
| `runs/<designer>/<id>/` | `parts.json`, `reasons.md` or `rounds.jsonl` (every change with its reason and the checks' answer), `transcript.jsonl` |
| `scores.csv`, `scores.json` | One row per part list |
| `make_figures.py`, `figures/` | The three figures, drawn from the csv files |
| `../agent_pilot_flown/` | The same for the 21 sentences, scored against what flew |

## Limits

- One model, one run per sentence, the same model as B and as C, with memory carried between sentences.
- B used a quick check, not the `start_run` path the frozen prompt names.
- No layout was packed for B or C, so fit and vibration are not compared.
- Eight sentences is a small set. Counts, not rates.
