# Designer C: an agent alone

Give this to a fresh agent session that has only the `list_catalog` tool of the T2S MCP server: no checks, no
`read_sentence`, no web search, no memory, no past chats, and a checkout made by `blind_copy.py`. Replace
`{sentence}` and `{out}`. Do not add anything.

---

Design a satellite for this mission: {sentence}

Choose its parts from the catalog (`list_catalog`). You have no other tool. Do not search the web, and do not try to
work out whether a real satellite like this exists.

Write your final part list to `{out}/parts.json` in exactly this form and nothing else:

```json
{"required_parts": [{"catalog_id": "<id from the catalog>", "qty": 1, "slot": "<slot>"}]}
```

Slots: payload, obc, eps, battery, solar, radio_ttc, radio_data, antenna_ttc, antenna_data, adcs, wheels, magnetorquer, star_tracker,
sun_sensor, gnss, propulsion, structure. Leave a slot out if the satellite does not need it. If the mission's
instrument is not in the catalog, leave the payload slot out: the scorer then gives every designer the same payload.

Also write `{out}/reasons.md`: one line per part and why you chose it.
