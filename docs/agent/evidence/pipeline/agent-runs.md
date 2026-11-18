# Real runs of /t2s-design (2026-11-17)

Headless Claude Code (`claude -p`, Claude Code 2.1.326, its default model) in the worktree, with only the t2s-v4 MCP server (`--strict-mcp-config --mcp-config v4/mcp.json`), the Agent tool and the t2s-v4 tools allowed, and Bash, Edit, Write, the web, `generate_part` and `propose_layout` disallowed. Adrian allowed up to three runs on his Claude plan (no app API key). The raw stream logs are kept outside git (they hold local paths); this file has what they show.

## Run 1

Prompt: `/t2s-design Design a 6U CubeSat that images California wildfires.`

- Stage agents, in order: t2s-requirements
- Tool calls: ReadMcpResourceTool 2, check_design 2, Agent 1, validate_brief 1, ListMcpResourcesTool 1
- Cost at list price (plan usage): $0.51

The lead's final answer, word for word:

> The requirements stage is done. It turned your mission into a validated 6U brief. You gave the mission and the size. check_design counts 23 requirements set, and 15 of those are ASSUMED. The ones it could read:
>
> - **Orbit:** sun-synchronous, picked by the Builder.
> - **Lifetime:** about 3 years, the Builder's default. The Builder already flags that a 3-year life may need propulsion.
> - **Mass and balance:** at most 12.0 kg, with the centre of mass inside ±45 × ±20 × ±70 mm. Both limits come from CubeSat Design Specification (CDS) Rev 14.1.
> - **Gaps:** 2.2 mm between parts and 1.2 mm to the wall, V4's defaults.
> - **Power:** at least 20 % energy margin.
> - **Camera and data:** 3 spectral bands, plus a default ground sample distance and daily data volume. The tool doesn't show which bands or what values yet.
>
> It also gave an early warning for the next stage. The camera the Builder would pick (Mantis) runs too cold in this orbit, at about −1.3 °C on average against an allowed 10 to 30 °C.
>
> Before I choose parts, three questions:
>
> 1. **Do you need to see active fire through smoke and at night, or are visible and near-infrared images of smoke and burn scars enough?** Seeing active fire needs short-wave infrared (about 1.6 to 2.2 µm) or thermal infrared (about 3.9 µm or 8 to 12 µm). That choice changes the camera, its power and its thermal design the most. *If you don't say, I'll keep the Builder's 3 bands.*
> 2. **How sharp do the images need to be?** About 30 m per pixel maps fire edges across California. About 5 m or finer shows roads and buildings. This sets the camera's aperture, how precisely the satellite must point, and how much data it sends down each day. *If you don't say, I'll keep the Builder's default.*
> 3. **How often must it see a fire, how fast must images reach firefighters, and for how many years must it work?** This sets the orbit's local time (fires usually peak in the afternoon), the ground station and downlink, and whether it needs propulsion. *If you don't say, I'll keep one satellite in the Builder's sun-synchronous orbit with a 3-year life and its default ground station.*
>
> You can answer any of them, or say "use the defaults."

## Run 2

Prompt: `/t2s-design Design a 6U CubeSat that images California wildfires. (This is a headless test run: nobody can answer questions, so keep the Builder defaults, make no trade-off, and carry every question and trade-off into your final answer.)`

- Stage agents, in order: t2s-requirements, t2s-subsystems, t2s-layout, t2s-verification, t2s-build
- Tool calls: check_design 12, list_catalog 6, Agent 5, ReadMcpResourceTool 4, validate_brief 3, get_run 3, get_variant 3, SendMessage 2, get_pipeline 2, explain_check 2, recommend_packers 1, start_run 1, ToolSearch 1, compare_variants 1, get_steps 1, certify_layout 1, get_outputs 1, generate_build_log 1
- Cost at list price (plan usage): $4.09

The lead's final answer, word for word:

> The design isn't verified. The layout fits in the 6U, but one Verification check fails (the camera is too cold) and 8 checks lack the makers' data to decide. This is a conceptual design from published catalog data, and it is not flight-ready.
>
> **Headline from `get_pipeline`:** "The layout fits, but 1 check on the parts and the whole satellite fails. 8 more lack the published data to decide. Nothing checks structure and vibration or radiation yet."
>
> **Watch it here:** http://127.0.0.1:8769/?run=run-20261117-030337-904d (run `run-20261117-030337-904d`, best layout `v4-s1`)
>
> | Stage | Status | What the tools say |
> |---|---|---|
> | 1 Prompt | Given | "6U CubeSat imaging California wildfires" |
> | 2 Requirements | Given | "24 set, 15 ASSUMED". I kept the Builder's defaults because nobody could answer. |
> | 3 Subsystems | Not proven | "30 of 37 pass, 7 without data" |
> | 4 Layout | Pass | "8 of 8 placed", certified, 6 of 6 layout checks pass |
> | 5 Verification | Fails | "1 of 25 fail, 1 without data, 4 not checked yet" |
> | 6 Build package | Not checked yet | "Buy list only" |
>
> **The design:**
> - **Parts:**
>   - Dragonfly Aerospace Mantis camera
>   - Blue Canyon XACT-15 attitude control
>   - AAC Clyde Space STARBUCK-NANO power unit, OPTIMUS-40 battery, one PHOTON-SIDE (3U) solar panel and KRYTEN-M3 computer
>   - AAC Clyde Space PULSAR-UTRX UHF radio and Satlab SRS-4 S-band radio, with ISISPACE antennas
>   - Spacemanic Celeste GNSS receiver
>   - GomSpace NanoStructure 6U Mk2 frame
> - **Mass:** 3.24 kg in total, from catalog masses.
> - **Fit:** the parts fill 25.1 % of the space. The centre of mass is 9.88 mm from centre, inside the CDS Rev 14.1 box of ±45 / ±20 / ±70 mm. The smallest gap between parts is 2.202 mm against the 2.2 mm required.
> - **Orbit:** 560 km, 97.6°, sun-synchronous, crossing the equator southbound at 10:30. This comes from V3's Builder analysis: the lowest altitude whose natural lifetime is at least 1.5 times the ASSUMED 2-year mission.
>
> **What fails and why**
> - **`builder:thermal:0`:** the Mantis camera's orbit-average temperature is −1.1 °C, outside its 10 to 30 °C range.
>   - The figure comes from V3's Builder, which models orbit-average temperatures only.
>   - The tool names no source for the 10 to 30 °C range, and `explain_check` cannot explain this check.
> - **No fix without a trade-off:** the design went back to Subsystems once. Nothing fixed it without giving up a requirement.
>   - The catalog has no heater, strap or insulation part.
>   - The brief has no thermal setting.
>   - Swapping other parts moved the camera only between −1.2 and −0.8 °C.
> - **No trade taken:** nobody could approve one in this run.
>
> **Without data (8):**
> - **Mantis:** it publishes no spectral bands, so whether it covers SWIR can't be decided.
> - **XACT-15:** it publishes no attitude knowledge and no power. So the power margin (+33.92 % against at least 20 %) is not proven, and "more panels may be needed".
> - **Other parts:** the PHOTON-SIDE size, the STARBUCK-NANO maximum input power and the KRYTEN-M3 supply voltage are not published.
> - **GNSS antenna:** the catalog has none.
>
> **What nothing checks yet:**
> - **Not modelled:**
>   - structure and vibration (the launch levels are ASSUMED NASA GEVS)
>   - radiation
>   - heat paths between parts
>   - the real part shapes (all 12 parts are IDEALIZED "simplified shape" boxes)
> - **Outside parts:** the solar panel and two antennas are never placed or checked. Nobody has checked whether a single "3U" panel or an antenna sold "for 1U-3U" suits a 6U.
> - **Not designed:** brackets, harness, insertion order and tests.
>
> **Questions for you.** I kept the defaults and traded nothing.
> 1. Does finding fires need thermal infrared, night passes or a pixel size other than 30 m? The default is 30 m in red, green, blue, near-infrared and SWIR, daytime only.
> 2. Do you need a fire imaged within hours, or all of California mapped? The default is 5 chosen sites a day, revisited every few days.
> 3. How long must the mission last? The default is 2 years, and the 560 km orbit follows from it.
> 4. Keep SWIR with the Mantis, which fails its temperature range? Or drop SWIR for a Simera Sense MultiScape100 or HyperScape100? Those weigh 1.26 kg against the Mantis's 0.5 kg and pass the 30 m and temperature checks, but cover 2 of the 3 bands.
> 5. Would you accept a heater or SWIR camera from outside the catalog? The tool can't credit it, so the check would keep failing. Or would you accept heater power, or a different orbit, to warm the camera?
>
> **Tool problems this run turned up, for the team:**
> - Before packing, `check_design` said Verification was "1 of 18". After packing, `get_pipeline` says "1 of 25", and its "4 not checked yet" names only 3.
> - `get_pipeline` works out the mass properties at 2.955 kg, leaving out the 0.285 kg of outside parts, yet its list of left-out parts is empty.
> - The buy list has 1 solar panel, but the power check talks about "panels".
> - The build log says `"verdict": "certified"`. That covers the layout only.
> - The brief exists only in the run record, not under `benchmarks/briefs/`, because I had no file-writing tool.
>
> The build log is at `v4/data/buildlogs/run-20261117-030337-904d/index.html`. The buy list has no prices, so every line needs a quote.
