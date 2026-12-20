# What the reader missed in the second set

Found 2026-12-19 from `../three_designers/scores.json` (the "read" and "not_used" lists). Not fixed. Each line is a
ready test case for whoever takes the reader (V7-OPEN section 3).

| Sentence words | What a person reads | What the reader did |
|---|---|---|
| "sounds the atmosphere with a 0.9 kg microwave radiometer that needs 5.5 W" (MiRaTA) | science mission, payload 0.9 kg, 5.5 W | no mission type, payload mass and power not taken, placeholder block |
| "a wide-angle imaging polarimeter that measures aerosols and clouds, pointing at the ground" (HARP) | science or Earth observation, looks down | no mission type, no pointing |
| "a hyperspectral imager that looks at the Sun through the atmosphere to measure ozone, and a 0.15 kg plasma probe that needs 1.5 W" (PICASSO) | science, Sun-pointing, a second payload of 0.15 kg | no mission type; it did note that the catalog cameras are not built for a gas |
| "a radiometer under 1 kg that needs 1.9 W" (RAVAN) | payload at most 1 kg, 1.9 W | mission type found; mass taken as the default 1.33 kg, power not taken |

Pattern: a mass or power is taken only when it sits right beside a word the reader knows for the payload. An
instrument's name between the number and that word loses it. And "measures" alone does not set a science mission.

The reader said so each time ("no word set the kind of mission, so the payload below is a placeholder block"), so
nothing was hidden. But 3 of 12 plain sentences is too many to leave.
