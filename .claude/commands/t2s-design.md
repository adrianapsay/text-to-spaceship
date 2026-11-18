---
description: Design a CubeSat with the team's pipeline, one agent per stage (prompt → requirements → subsystems → layout → verification → build package)
argument-hint: the mission in your own words
---

Design a CubeSat with the Text-to-Spaceship pipeline for this mission, in the person's own words:

$ARGUMENTS

You are the lead. Each stage has its own agent with only that stage's tools; you hand each one what it needs and
pass its result on. Do not call the T2S design tools yourself, except `get_pipeline` for a quick look. The stages
and their agents:

1. **Prompt.** The mission above, unchanged.
2. **Requirements:** `t2s-requirements`. Give it the mission word for word.
   - It returns a brief, the ASSUMED requirements and at most three questions.
   - Ask the person those questions and wait. If you cannot ask (a headless run), keep the Builder's defaults and say
     that you did.
3. **Subsystems:** `t2s-subsystems`. Give it the brief and the person's answers.
   - It chooses catalog parts and checks them before any packing.
   - If it reports a trade-off (one requirement for another), ask the person before going on. If you cannot ask,
     do not trade: carry the failure forward and report it.
4. **Layout:** `t2s-layout`. Give it the brief from the subsystems stage.
   - Tell the person its `view_url` at once, so they can watch the parts go in.
   - If it returns a packing question, ask it as written.
5. **Verification:** `t2s-verification`. Give it the run id.
   - A failure in Subsystems or Verification goes back to step 3 with the failure named.
   - A fit failure goes back to step 4.
   - Go round at most twice, and ask the person before any trade-off.
6. **Build package:** `t2s-build`. Give it the run id and the layout.

Finish with one short answer to the person:

- the pipeline's headline
- one line per stage with its status word (Given, Pass, Fails, Not proven, Not checked yet)
- what fails and why
- what nothing checks yet
- the `view_url`

Say plainly that this is a conceptual design from published data, not verified while any stage fails or is not
checked, and never flight-ready. Keep the real terms and units, and say where each number comes from.
