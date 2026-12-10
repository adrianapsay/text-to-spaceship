# V7: what the team has to decide

Written at the end of the overnight session of 2026-12-10. Each item is something the work ran into that is a
judgement, not a bug. Nothing here was done.

## 1. Three changes that reach V3 and V4

All three are on by default for everyone, not behind a V6 switch. Keep or revert.

- **The same sentence now gives the same parts on every run** (`backend/src/t2s/builder/recommend.py`, `rank`). The
  ranking compares prices in the currency most candidates list, and took a tie from the order of a Python set, which
  changes from run to run. In six runs of the radar sentence with six set orders, one came out with different reaction wheels,
  and with them a different computer, power board and battery. A tie now goes by the currency's name. Found in the last
  hour of the session by running the saved sentences again and comparing parts. One saved design (the 12U
  technology demo) had been made on the other side of the tie and was rerun.

- **Mission words match at the start of a word** (`backend/src/t2s/builder/intake.py`, `_hits`). "raises its orbit"
  was read as a communications mission because "raises" holds "ais". "star tracker" no longer counts as astronomy.
- **Layouts that tie go to the better balanced one** (`v4/server/t2s_v4/contract.py`, `rank_key`, `RANK_TIE`).
  Before, a tie on verdict, checks and fill went to the first packer by name. `v4/fixtures/run-sample/compare.json`
  was reordered to match.

## 2. 1U and 2U frames

A 1U or 2U gets parts and budgets but no layout. 3 of the 12 sentences in the first sweep hit this, and a first
student satellite is often a 1U. Not done because a wrong small layout is worse than a clear "no layout", and it
touches V4's contract. The places:

- `backend/src/t2s/core/formfactor.py`: `FORM_FACTORS` (envelope, centre-of-mass box and mass from the CubeSat Design
  Specification: 1U 100 x 100 x 113.5 mm).
- `backend/src/t2s/builder/send.py`: `FORM`.
- `v4/server/t2s_v4/contract.py`: `FormFactor`, and the three field descriptions that list the sizes.
- `v4/server/t2s_v4/briefs.py`: `PACKED` and two messages.
- `v4/server/t2s_v4/engine/parts.py`: `PACKED_SIZES`. `engine/certify.py`, `engine/builder_fill.py`, `pipeline.py`
  (two maps), `service/core.py` (two maps and one message), `guidance.py` (`NEXT_SIZE`).
- `v4/server/t2s_v4/mcp_server.py`: the `form_factor` type, `not_packed`, two descriptions. `cli.py`: `--form-factor`.
- `v6/server/t2s_v6/design.py`: `FORM_FACTOR`.
- About ten V4 tests use 2U as the size V4 does not pack. They would move to 1.5U.
- The stack model in `stage2_model.py` has not been tried in a frame 113 mm long.

## 3. The reader

The sentence reader is about 60 fixed patterns. Each sweep of new sentences found wordings it missed: a radar read
as a camera, "raises" read as AIS, "maps forests at 5 m resolution" read as no mission at all. Each was fixed with one
more pattern, and the next sweep found others. Since this session a sentence with no kind of mission read gets a red
warning instead of a silent default. The team's plan is an agent as the designer (`t2s4 design --parts`, the
`design_as_the_designer` prompt): the agent reads the sentence and the patterns stop mattering. Decide whether the
pattern reader stays as the page's front door.

## 4. The default pixel size

"Design a CubeSat that takes pictures of Earth" names no size and no pixel size. The Builder works to 10 m, and
that default picks a 6U with a 1.7 U camera (5.5 kg). A 3U with an 18 m camera (3.1 kg) answers the same sentence.
The same default gives a high school that asks for "as cheap as possible" a 6U. When the sentence names the size,
this session made the default a note instead of a requirement. With no size named, it still drives the size.

## 5. First frequency under 100 Hz on 6U and 12U

The 6U laser design reads 62 Hz and the 12U technology demo 74 Hz. The frame model is 2 mm walls with no cross
members, and the stack's ribs to the walls are assumed, not designed. Options: design the ribs as real parts and put
them in the model; add a mid frame to the 6U and 12U frame model; or keep the result as a stated limit. A validated
model of a fully loaded 12U with minimised walls came out above 70 Hz (Miller, AFIT, 2016), so the number is not
absurd, but the app still shows it as failing its 100 Hz guide.

## 6. Thermal

Every design with a Dragonfly imager fails "temperature range": the one-temperature balance puts the satellite near
0 °C and those imagers work from 10 °C. The page now says how much heat would hold the whole satellite at the part's
minimum (5 to 12 W, an upper bound). No heater is designed or budgeted. Decide whether a heater becomes a part the
picker can add.

## 7. Power on a 12U

A 12U imager comes out with +1 to +7 % energy margin against a 20 % target. The catalog has no deployable panel
that the picker accepts for a 12U.

## 8. The experiment that was not run

`v6/docs/EXPERIMENT.md` is the three-designer protocol (the app, an agent with the tools, a person with the tools) on
the same sentences. The MinXSS comparison in this session was not blind: the designer part list was written knowing
what flew.

## 9. Known test failures

- `v4/tests/test_live_view.py::test_no_home_path_or_user_name_in_the_feed` fails for a user named `root` (the test
  looks for the user name in the feed and "root" is a common word). It fails without this branch too.
- `backend/tests/test_gd_evaluate.py::test_ritz_cutoff_is_scale_free_and_above_the_noise_floor` fails with and
  without this branch.
- `backend/tests/test_builder_cad.py::test_a_step_file_round_trips_to_a_millimetre_stl` fails about one run in
  ten: it asserts the STEP converter's peak memory is over 10 MB, and some runs measure 9.1 MB. This branch does not
  touch that code.
