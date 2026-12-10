# T2S on the web (draft)

The merge and its limits are described in `README-V4V6.md` at the repo root. In short:

- **The engine** runs in a container with a disk (`Dockerfile`, `fly.toml`). It serves the t2s-v4 MCP server over
  HTTP at `/mcp` (port 8770), for the claude.ai connector, and the REST API at `/api/v4` (port 8769), for the page.
- **The page** is the V4 frontend, on Vercel (`vercel.json`). Its `/api/v4` calls are passed on to the engine.
- **Sign-in** is OAuth through a provider that claude.ai can register with dynamically (WorkOS AuthKit or Clerk).
  A person adds the connector URL in claude.ai, signs in, and their own Claude makes the tool calls.

Nothing here has been built or deployed yet. The MCP server's HTTP mode and token check have been run locally only
(see "Checked so far").

## Steps (each needs an account: Adrian's call)

1. **Sign-in provider.** Create a WorkOS AuthKit (or Clerk) app. Turn on dynamic client registration (claude.ai
   registers itself). Add `https://claude.ai/api/mcp/auth_callback` as a redirect URI. Note the issuer URL.
2. **Engine.** With the Fly CLI from the repo root:
   `fly launch --no-deploy --copy-config --config deploy/fly.toml`, then
   `fly volumes create t2s_data --size 10`, then
   `fly secrets set T2S_MCP_ISSUER=<issuer> T2S_MCP_PUBLIC_URL=https://<app>.fly.dev/mcp`, then
   `fly deploy --config deploy/fly.toml`.
3. **Page.** Import the repo in Vercel, copy `deploy/vercel.json` to the repo root (or set it as the project's
   config), and point its rewrite at the engine's REST address.
4. **Connector.** In claude.ai: Settings → Connectors → Add custom connector → `https://<app>.fly.dev/mcp`. Sign in.
   Ask Claude for a design and watch it on the Vercel page.

## Before anyone outside the team uses it

- **Each person's runs are not kept apart yet.** Every signed-in person sees every run, and the live view shows
  every person's calls. Fix it before opening the connector beyond the team: give each token subject its own data
  folder.
- **The REST API has no sign-in.** In hosted mode (`T2S_V4_HOSTED=1`) it answers reads only. Anyone with the address
  can still read runs.
- **`generate_part` is off when hosted.** It runs a caller's Python script, and its sandbox was made for one
  computer, not for strangers.
- **One design at a time** (`start_design`), and one structure check at a time. Two vCPU and 8 GB hold one
  structure check (about 2 GB peak on a 6U) beside one packing run.
- **CalculiX from Debian** is 2.21; the Mac and Windows setups pin 2.23. The bracket check's numbers can move in the
  last digits. Compare one bracket run before trusting it.
- **claude.ai stops waiting for a tool call after 300 s.** Every long tool here (start_run, start_design,
  check_structure, attribute_constraints) starts work and returns, and a second call follows it. Keep `wait_s` at or
  under 30 when calling through claude.ai.

## Checked so far

Run locally with `python -m t2s_v4.mcp_server --http`, `initialize` and a tool call over HTTP work. A call with no token
gets 401 with the resource metadata that names the issuer, which is how claude.ai finds the sign-in. A forged token
gets 401. `v4/tests/test_hosted.py` covers the token check.
