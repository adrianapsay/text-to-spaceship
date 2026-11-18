# Impeccable (resource note, Phase 0)

## 1. What it is
Impeccable is an open-source (Apache-2.0) design skill for coding agents that gives them a shared vocabulary
of about 24 commands (`shape`, `critique`, `audit`, `distill`, `quieter`, `layout`, `typeset`, `clarify`, `adapt`,
`harden`, `polish`, `live`...) for steering and reviewing UI work. It adds a deterministic detector (62 rules, no LLM)
for "AI slop" tells such as nested cards, overused Inter, purple gradients, side-tab borders and low contrast, and it
keeps durable context in `PRODUCT.md` (users, goals, constraints) and `DESIGN.md` (colors, type, spacing, components).
It is already installed in this repo (v4.8.0) and wired up in `CLAUDE.md`; `PRODUCT.md` and `DESIGN.md` exist at the repo root.

Sources actually read: https://github.com/pbakaus/impeccable (via web fetch, summarised by the fetch tool),
https://impeccable.style/ (same), and the local `.claude/skills/impeccable/SKILL.md` (command table, routing, hooks, doctor).
Not opened: the individual files in `.claude/skills/impeccable/reference/` (not read in full), the Chrome extension.
Detail beyond those reads falls back to `docs/third-brain-resources.md` (unverified), including the note that
classmates find the skill matters less with newer models.

## 2. Ideas T2S should use
- **Audit V3 before V4 (Phase 3 principle 9).** Run `/impeccable audit` and `critique` on the Builder, packing
  optimiser and Benchmarks screens; record P0-P3 findings in `docs/agent/evidence/` as the "what to avoid" list
  for V4. Re-run on V4 in 3f and show before/after.
- **Detector on the running app, not only files.** `DO_NOT_TRACK=1 npx impeccable detect http://localhost:8769`
  (V4 port). Contrast rules only fire on a rendered page. Check both themes, since the file scan mixes light and dark tokens.
- **PRODUCT.md and DESIGN.md as the V4 spec input.** Update them for V4 (brief-first, certified vs not certified,
  concept-level status) so every subagent designer reads the same context. Cite them in the 3a spec as "Inspired by".
- **Use `shape` for each new V4 screen** (brief editor, variants explorer, check panel) before any code, then
  `distill`, `layout`, `clarify` per problem, `polish` last. One command per problem, narrow targets work better.
- **Mode awareness.** The skill separates Operate and Read surfaces (precision and restraint) from Persuade ones.
  V4's results screen is Operate: keep the model central, units and sources visible, color only for check status
  (with icon or word) and part category. The landing view (nTop-style claim) is the only Persuade surface.
- **Design multiples in 3d.** `generate` and `live` produce variants of an element; the same idea fits our 3-5
  designer subagents, each on its own branch, compared against the principles. Use the command vocabulary
  ("quieter", "denser") in the subagent briefs so directions differ on purpose.
- **Detector as a gate in CI/Phase 3f.** `npx impeccable detect` returns JSON and exit codes; add it to the V4
  checklist with the existing rule that colorblind-safe palettes and units on every color map are required.
- **Doctor.** `/impeccable doctor` flags stale PRODUCT.md/DESIGN.md after V4 changes tokens; run before 3f.

## 3. Things to avoid
- **Live mode** (`/impeccable live`): its Apply can launch `claude` or `codex` with approvals and sandboxing off.
  `CLAUDE.md` already forbids it. Never use it in an unattended overnight run.
- **`hooks on`** runs the detector after every UI edit even when other commands are denied; only on user request.
- **Telemetry:** set `DO_NOT_TRACK=1` on every call; do not send project details.
- **Treating findings as law.** Inter and em-dash rules are taste. The user and `PRODUCT.md` win; log overruled
  findings with the reason. Contrast warnings from file scans can be false alarms.
- **Decoration over clarity.** Do not let `bolder`, `delight` or `overdrive` touch check panels, units or status.
- **Over-reliance.** Score `critique` output against what spacecraft engineers need, not generic polish.
- **Colon-style UI copy** (user memory rule): write sentences, not "Label: explanation".

## 4. Plan phases affected
- **Phase 0:** verify PRODUCT.md/DESIGN.md are current; first `audit` of V3 (read-only, no code changes).
- **Phase 3 (principle 9), 3a:** spec cites DESIGN.md; visual direction written with command vocabulary.
- **3b:** vertical slice screenshots checked with the detector on the running app.
- **3d:** design multiples briefs use `shape`/`generate` ideas; no live mode.
- **3e:** per-feature `distill`/`layout`/`clarify`/`adapt` (phone width, no sideways scroll); 3e.7 honest-status copy via `clarify`.
- **3f:** `audit` V4, fix cheap items, before/after screenshots, detector run in both themes.
- Not affected: Phases 1, 2, 4-7 (except Phase 4 build-log page styling, minor).
