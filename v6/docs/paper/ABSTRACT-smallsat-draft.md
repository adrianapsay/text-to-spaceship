# Draft abstract for the Small Satellite Conference 2027

Status: draft of 2026-12-19, for the team and the advisor to edit. Authors and order are not decided. The conference's
site lists the abstract deadline as 2 February 2027; check its page for the length limit and the session list before
sending. Every number below is in the repository with its data file. Nothing here depends on work not yet done.

## Title options

1. From One Sentence to a Checked CubeSat: What an Automated Designer Gets Right and Wrong Against 21 Satellites That Flew
2. Scoring an Automated CubeSat Designer Against Flight Hardware
3. Text to Spaceship: An Open Conceptual Design Tool That Reports Its Own Failures

## Abstract (about 350 words)

Tools that generate engineering designs from plain language are arriving faster than ways to judge them. We present
Text to Spaceship, an open tool that takes one sentence describing a CubeSat mission and returns a conceptual design:
commercial parts chosen from a catalog of 529 with published data, power, thermal, orbit-life and radiation budgets, a
packed layout in a 3U, 6U or 12U frame with the boards in a stack on four rods, and a structural check under launch
loads. Each result is labelled as passing, failing, an estimate, lacking published data, or not checked. Missing data
never counts as a pass.

We then ask how close such a tool comes to real hardware. We wrote a plain sentence for each of 21 CubeSats that
reached orbit, stating only what a customer would know, and compared the tool's design with published figures for the
satellite that flew. Seven satellites were used while developing the tool. Fourteen were held out, and the sentences
for the last twelve were committed before the tool was run on them.

On the seven development satellites, design mass came out at a median 0.98 of flown mass. On the twelve held-out
satellites with a published mass it was 0.72, with five of twelve within 30 % and a range of 0.49 to 1.44 (0.74 against
a second reference for the flown masses). Attitude control hardware matched the flown class on 2 of 10: eleven of
seventeen flown satellites carried a star tracker and the tool chose one on five. A breakdown by subsystem shows why: everything except the payload
weighs nearly the same in every design of a given size, while flown satellites of one size differ by a factor of two.
The catalog also lacks most science instruments, so 17 of 21 payloads were placeholder blocks.

We report these gaps as the main result. The development set flattered the tool, the held-out set did not, and the
comparison located the error in the bus mass model and the attitude selection rules rather than in the layout. We
release the tool, the 21 sentences with their sources, and the scoring scripts so that other automated designers,
including language-model agents, can be scored the same way.

## What would make it stronger before the deadline

- The three-designer experiment (`v6/experiments/three_designers/`): the same 21 sentences given to an agent with the
  tools and an agent without. If it is run by mid January, the abstract's last paragraph becomes a result instead of
  an offer.
- A third source for the six flown masses where the two references differ by a quarter or more
  (`v6/experiments/2026-12-19/second_source/RESULTS.md`). The two agree within 10 % on only 8 of 18.
- One sentence on the layout result for the 21 (how many get a certified layout), from the runs of 2026-12-19.

## What not to claim

- That a design is valid or flight-ready. "Certified" is the layout gate.
- That 0.72 is a property of automated design in general. It is this tool, this catalog, these 12 satellites.
- That the agent is better or worse than the fixed picker. That experiment has not been run.
