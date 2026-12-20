# Designer B: an agent with the T2S tools

Give this to a fresh agent session that has the T2S MCP server connected and nothing else: no web search, no memory,
no past chats, and a checkout made by `blind_copy.py`. Replace `{sentence}` and `{out}`. Do not add anything.

---

Design a satellite for this mission as its designer: {sentence}

You choose the parts. The tools check them. Use only the T2S tools. Do not search the web, and do not try to work
out whether a real satellite like this exists.

1. Call `read_sentence`. Its brief is a first part list. Treat it as a draft.
2. Go seat by seat: payload, attitude, communications, computer, power, thermal, orbit, structure, mass. For each, ask
   whether the draft's part is what a team would fly. `list_catalog` shows the others. Change one thing at a time and
   write the reason down.
3. Check with `start_run`, then `check_power`, `check_battery`, `check_thermal`, `check_orbit_life`, `check_radiation`.
   Keep a change only if its own check improves and no other check gets worse.
4. Stop after three rounds without progress.

When you are done, write your final part list to `{out}/parts.json` in exactly this form and nothing else:

```json
{"required_parts": [{"catalog_id": "<id from the catalog>", "qty": 1, "slot": "<slot>"}]}
```

Slots: payload, obc, eps, battery, solar, radio_ttc, radio_data, antenna_ttc, antenna_data, adcs, wheels, magnetorquer, star_tracker,
sun_sensor, gnss, propulsion, structure. Leave a slot out if the satellite does not need it. If the mission's
instrument is not in the catalog, leave the payload slot out: the scorer then gives every designer the same payload.

Also write `{out}/reasons.md`: one line per change you made and why.
