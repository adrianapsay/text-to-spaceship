# Where the mass goes

Run on 2026-12-19, V7 code unchanged. The fixed picker on all 21 flown-mission sentences, mass by subsystem.
Data: `mass_breakdown.csv`. Figure: `figures/where_the_mass_goes.png`. Script: `mass_breakdown.py`.

## What the data shows

- **The bus is nearly a constant.** Without payload and thruster, the thirteen 3U designs weigh 1.85 to 3.23 kg
  (median 2.59) and the eight 6U designs 4.25 to 6.20 kg (median 4.47). The structure is the same part every time
  (0.24 kg for a 3U, 0.67 kg for a 6U) and the computer is 0.06 kg in all 21.
- **So the total moves with the payload, and the payload is mostly a default.** 19 of 21 got a placeholder block. Where
  the sentence gives no payload mass, the block is a third of the satellite at 1.33 kg per U (a rule set on
  2026-12-10 after looking at the tuned seven), or 0.5 kg where no kind of mission was read.
- **That is why the tuned seven match and the rest do not.** For the flown mass to come out right with this bus, the
  payload would have to weigh 0.4 to 3.5 kg on the 3U satellites and 1.5 to 7.5 kg on the 6U ones. The default
  cannot follow that.
- **The reader lost two payload masses the sentences state.** MiRaTA's sentence says "a 0.9 kg microwave radiometer"
  and got 0.5 kg. RAVAN's says "a radiometer under 1 kg" and got 1.33 kg.

## What it suggests (not done, and not to be tuned on these satellites)

1. The bus is probably too light in a way a real team would recognise: a 0.24 kg structure is a bare primary frame
   with no side panels, fasteners or brackets, and a 0.06 kg computer is a bare board. ISISPACE lists its 3U primary
   plus secondary structure at 0.30 kg before panels. A next step is a bus mass check against published CubeSat mass
   budgets by subsystem, which needs new sources, not these 21 totals.
2. Flown satellites of one size differ by a factor of two in mass (3U: 3.0 to 6.0 kg here). No rule that depends only
   on size can match that. The sentence has to carry the payload mass, or the tool has to ask for it.
3. Asking is cheap. A design whose payload is a placeholder could say "payload mass assumed: 1.33 kg per U. Give the
   real mass" at the top of the page, the way it already warns when no mission is read.

## Limits

- Flown masses are single published figures, often rounded.
- The subsystem split is T2S's own. No flown subsystem budget was collected, so nothing here says which subsystem is
  off, only that the sum of everything but the payload barely varies.
