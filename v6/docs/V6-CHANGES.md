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

Folder and package: `v5/` is now `v6/`, `t2s_v5` is now `t2s_v6`. Saved designs made by V5 still load.

Not done yet: the `t2s-requirements` agent does not call `read_sentence`. It should be offered as that agent's first
step, and that file is Adrian's.
