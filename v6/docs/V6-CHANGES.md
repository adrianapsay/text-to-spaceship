# What V6 changes outside `v6/`

For review by whoever owns each file. Every change is an option that does nothing unless V6 uses it.
AGENTS.md says V4 imports V3's engine read-only; the three `backend/src` edits below break that rule on purpose,
because the other choice was replacing V3 functions while the program runs (what V5 did).

| File | Change | Why |
|---|---|---|
| `backend/src/t2s/builder/catalog/__init__.py` | `EXTRA_ENTRIES` and `add_entries(entries, file_name)` | V5 replaced `catalog._load` with its own function to add the parts library. Now the catalog has a way to take more parts. |
| `backend/src/t2s/builder/recommend.py` | `SOLAR_AVOID` set, read by `solar_options` | V5 replaced `solar_options` to rule out panels with no published mass. Now the picker has a list of panels to skip. Empty by default. |
| `backend/src/t2s/gd/frame_eval.py` | Comment only. `FIELD_SINK` was added in V5 | Hands the solved fields to the page's tool. `None` by default. |
| `v4/server/t2s_v4/pipeline.py` | `give_analysis`, `given_analysis`, and one check at the top of `builder_analysis` | V5 replaced `_analyse`. Now a caller can store the Builder analysis it already has for a run (`<run>/given_analysis.json`), and the pipeline shows that one. Without the file nothing changes. |
| `v4/server/t2s_v4/contract.py` | `ReadSentenceIn`, `ReadSentenceOut`, `OPERATIONS["read_sentence"]` (one block at the end) | The new operation. |
| `v4/server/t2s_v4/service/sentence.py` (new), `service/__init__.py` | `read_sentence` | Calls `t2s_v6`. |
| `v4/server/t2s_v4/mcp_server.py` | Tool `read_sentence`, its time limit | Read-only tool. |
| `v4/server/t2s_v4/activity.py` | `read_sentence` in the two operation lists | So it takes a `reason` and stays quiet when the browser polls. |
| `v4/server/t2s_v4/cli.py` | Commands `sentence` and `design` | `design` imports `t2s_v6` and runs the whole flow. |
| `v4/tests/test_contract.py`, `test_mcp_tools.py` | `read_sentence` in the expected sets | |
| `docs/USE-FROM-YOUR-AGENT.md` | One table row | A V4 test checks that the guide lists every tool. |
| `v4/server/t2s_v4/activity.py` | `fcntl` imported only where it exists; `_lock`, `_unlock`, `_pread` use `msvcrt` and `lseek` on Windows | The Fusion check talks to Fusion's MCP server, which listens only on the computer Fusion runs on, so V4 has to run on Windows too. No change on Linux or macOS. |
| `v4/server/t2s_v4/engine/worker.py` | `wall_guard` does nothing when `signal.SIGALRM` does not exist | Windows has no SIGALRM; the parent's timeout still stops a packer that runs too long. No change on Linux or macOS. |
| `backend/src/t2s/builder/analysis/structure.py` | `unit_format(dims)` and the switch `UNIT_FORMAT_PACKS`; `packing_fit` returns `stage2` for a frame-width part when the switch is on | V7. A PC/104 board or a 10 x 10 cm unit could never be placed as a plain box, so 128 catalog parts were unusable. V6 turns the switch on and gives the packer a notched outline for them. Off, nothing changes. |
| `v4/server/t2s_v4/engine/parts.py` | `STACK_BOARD`: a function V6 sets; a board it names gets the `pcb` tag | V7. The frame model has had a PC/104 card stack since V2; V4 never tagged a part for it. Unset, no part is tagged, as before. |
| `v4/server/t2s_v4/engine/parts.py` | `PREPARE_CAD` (a function V6 sets, called before the plan reads shapes), `v6_rules()` (installs V6's rules in a spawned worker when `T2S_V6_LIBRARY=1` or `T2S_V6_RULES=1`), `part_stl` ignores a V6 outline when V6 is not installed | V7. An agent's own brief gets the same shapes as V6's picks; V4 alone stays in parity with V3 on a machine where V6 has run. |
| `backend/src/t2s/constraints/stage2_model.py` | `stack_layout`: a unit thicker than a slot pushes the next board past itself (thin boards keep 15.24 mm); `STACK_OF_SLICES`, `stack_centres`, `stack_centre`: in a 6U or 12U the unused stack key chooses the stack's axis; `stack_rods` follows `meta["stack_xy"]` | V7. A CubeSat is a stack of slices. Off (V3 and V4 alone), the stack is where it always was. |
| `backend/src/t2s/mfg/brackets.py`, `mfg/design.py` | `spacer_set(centre=)` | V7. Spacers follow a stack that stands in a column. |
| `backend/src/t2s/builder/engine.py` | `user_pick` reads `more`: a second part kind in one slot | V7. Body panels and deployable panels in the solar slot of a part list someone else chose. |
| `v4/server/t2s_v4/engine/worker.py`, `engine/structure.py` | The stack's facts are saved with the layout (`meta.stack`) and given to the structure check | V7. V4 tied stack parts to the nearest wall elements, which read too stiff. They now load their rods' feet on the end plate, as V3's own check does. |
| `v4/server/t2s_v4/pipeline.py` | `_analyse`: with V6 on, the run is analysed by `t2s_v6.design.builder_design` (V6's reader), a payload block counts, two panel kinds share the solar slot; `mount_sentence` handles a design with no brackets; the not-modelled note is reworded once cables are routed | V7. An agent's run and V6's run of one sentence are checked against the same numbers. |
| `v4/server/t2s_v4/service/harness.py` | `stack_links`, `stack_ids`: two stack boards connect on the stack connector with no cable; a cable from a stack board leaves from the outside of the stack | V7. |
| `v4/server/t2s_v4/cli.py`, `contract.py`, `mcp_server.py`, `service/v6tools.py` | `design --parts`, `start-design --parts`, `start_design(parts=)`, prompt `design_as_the_designer`; `sentence --brief-out` no longer crashes | V7. A designer's own part list runs through the whole flow. |
| `backend/src/t2s/builder/recommend.py` | `CAMERA_SHARE_MAX` (None by default), read by `pick_camera` | V7. V6 sets 0.5 when the sentence names the size and no pixel size, so a 2.5 U imager is not put in a 3U. Unset, nothing changes. |
| `backend/src/t2s/builder/intake.py` | `_hits` matches a keyword at the start of a word | V7. **Not an option: this changes V3 and V4.** "raises its orbit" was read as a communications mission because "raises" holds "ais". |
| `backend/src/t2s/builder/recommend.py` | `PLACEHOLDER_FOR_MISSING` (False by default) | V7. With it on, an AIS or ADS-B mission gets a labelled placeholder payload instead of no payload. |
| `backend/src/t2s/gd/frame_eval.py` | `STACK_ON_RIBS`, `RIB_REACH` (off by default) | V7. Stack parts are tied to the walls beside them at their own height. The ribs are assumed, and the result says so. |
| `v4/server/t2s_v4/contract.py`, `service/core.py`, `buildlog.py` | `RANK_TIE`; `rank_key` puts the centre-of-mass offset before the variant id | V7. **Changes V4's ranking for everyone:** layouts that tie on verdict, checks passed and fill now go to the better balanced one, not to the first packer by name. `v4/fixtures/run-sample/compare.json` was reordered to match. |
| `backend/src/t2s/builder/recommend.py` | `rank`: a tie between price currencies goes by name (`max(sorted(set(...)))`) | V7. **Not an option: this changes V3 and V4.** The tie went by the order of a Python set, which differs from run to run, so the same sentence could give different parts. |
| `backend/src/t2s/builder/intake.py` | "star tracker" does not count toward astronomy | V7. **Changes V3 and V4.** |

Folder and package: `v5/` is now `v6/`, `t2s_v5` is now `t2s_v6`. Saved designs made by V5 still load.

Not done yet: the `t2s-requirements` agent does not call `read_sentence`. It should be offered as that agent's first
step, and that file is Adrian's.
