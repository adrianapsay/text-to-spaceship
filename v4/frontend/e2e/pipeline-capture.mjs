// What v4/e2e/pipeline_demo_run.sh saved, read for the pipeline demos (docs/agent/live/PIPELINE-DEMOS-BRIEF.md):
// both parts' timelines merged, and every message of the conversation in order with the stage it belongs to. The lead
// session is "lead"; a stage agent's messages carry the parent_tool_use_id of the Agent call that started it, mapped to
// the agent's name (t2s-requirements, t2s-subsystems, t2s-layout, t2s-verification, t2s-build).
import fs from 'node:fs';
import path from 'node:path';

export const STAGES = {
  'lead': { n: 0, title: 'The lead' },
  't2s-requirements': { n: 2, title: 'Requirements' },
  't2s-subsystems': { n: 3, title: 'Subsystems' },
  't2s-layout': { n: 4, title: 'Layout' },
  't2s-verification': { n: 5, title: 'Verification' },
  't2s-build': { n: 6, title: 'Build package' },
};
const TOOL = /^mcp__t2s-v4__/;
const readJsonl = (f) => (fs.existsSync(f) ? fs.readFileSync(f, 'utf8').split('\n').filter(Boolean).map((l) => {
  try { return JSON.parse(l); } catch { return null; }
}).filter(Boolean) : []);

/** {parts, timeline, events, meta, realStart, realEnd}. events: {ms, part, stage, kind: prompt | answer | text | call |
 * result | handoff | stage_end, ...}. */
export function loadCapture(dir) {
  const parts = ['start', 'answer', ...Array.from({ length: 8 }, (_, i) => `answer${i + 2}`)]
    .filter((p) => fs.existsSync(path.join(dir, `stream-${p}.jsonl`)));
  // a part still running has no meta file yet: its start is its stream's first timestamp
  const meta = Object.fromEntries(parts.map((p) => {
    const f = path.join(dir, `meta-${p}.json`);
    return [p, fs.existsSync(f) ? JSON.parse(fs.readFileSync(f, 'utf8')) : { started: null, prompt: null, running: true }];
  }));
  const timeline = parts.flatMap((p) => readJsonl(path.join(dir, 'timeline', p, 'timeline.jsonl'))
    .map((e) => ({ ...e, ms: Date.parse(e.wall), blobDir: path.join(dir, 'timeline', p) })));
  timeline.sort((a, b) => a.ms - b.ms);
  const events = [];
  const agentOf = new Map();          // Agent tool_use id -> stage agent name
  const opOf = new Map();             // tool_use id -> op
  for (const p of parts) {
    const rows = readJsonl(path.join(dir, `stream-${p}.jsonl`));
    let first = true;
    for (const r of rows) {
      if (r.type !== 'assistant' && r.type !== 'user') continue;
      const ms = Date.parse(r.timestamp ?? '') || Date.parse(meta[p].started ?? '') || NaN;
      const stage = r.parent_tool_use_id ? (agentOf.get(r.parent_tool_use_id) ?? 'lead') : 'lead';
      const c = r.message?.content;
      if (r.type === 'user' && !r.parent_tool_use_id && first) {
        first = false;
        const said = meta[p].prompt ?? (typeof c === 'string' ? c : (c ?? []).map((x) => x.text ?? '').join(''));
        events.push({ ms: Date.parse(meta[p].started ?? '') || ms, part: p, stage: 'lead', kind: p === 'start' ? 'prompt' : 'answer', text: said });
        continue;
      }
      if (!Array.isArray(c)) {
        if (typeof c === 'string' && r.parent_tool_use_id) events.push({ ms, part: p, stage, kind: 'handoff', text: c });
        continue;
      }
      for (const b of c) {
        if (b.type === 'text' && r.type === 'assistant' && b.text.trim()) events.push({ ms, part: p, stage, kind: 'text', text: b.text.trim() });
        else if (b.type === 'text' && r.type === 'user' && r.parent_tool_use_id && b.text.trim()) events.push({ ms, part: p, stage, kind: 'handoff', text: b.text.trim() });
        else if (b.type === 'tool_use') {
          opOf.set(b.id, b.name.replace(TOOL, ''));
          if (b.name === 'Agent' || b.name === 'Task') {
            const who = b.input?.subagent_type ?? 'agent';
            agentOf.set(b.id, who);
            events.push({ ms, part: p, stage: 'lead', kind: 'delegate', id: b.id, to: who, text: b.input?.prompt ?? '', description: b.input?.description ?? '' });
          } else {
            events.push({ ms, part: p, stage, kind: 'call', id: b.id, op: b.name.replace(TOOL, ''), input: b.input ?? {} });
          }
        } else if (b.type === 'tool_result') {
          const text = Array.isArray(b.content) ? b.content.map((x) => x.text ?? '').join('') : String(b.content ?? '');
          const op = opOf.get(b.tool_use_id);
          if (op === 'Agent' || op === 'Task') events.push({ ms, part: p, stage: agentOf.get(b.tool_use_id) ?? 'lead', kind: 'stage_end', id: b.tool_use_id, text });
          else events.push({ ms, part: p, stage, kind: 'result', id: b.tool_use_id, op, error: !!b.is_error, text });
        }
      }
    }
  }
  events.sort((a, b) => a.ms - b.ms);
  const all = [...events.map((e) => e.ms), ...timeline.map((e) => e.ms)].filter(Number.isFinite);
  const realStart = Math.min(...all);
  const realEnd = Math.max(...all);
  return { parts, meta, timeline, events, realStart, realEnd };
}

/** The stages in the order they ran, each with its first and last event time. */
export function stageSpans(events) {
  const spans = new Map();
  for (const e of events) {
    if (e.stage === 'lead') continue;
    const s = spans.get(e.stage) ?? { stage: e.stage, from: e.ms, to: e.ms };
    s.from = Math.min(s.from, e.ms); s.to = Math.max(s.to, e.ms);
    spans.set(e.stage, s);
  }
  return [...spans.values()].sort((a, b) => a.from - b.from);
}

// command line: a summary of a capture (node e2e/pipeline-capture.mjs <capture dir>)
if (process.argv[1] && process.argv[1].endsWith('pipeline-capture.mjs')) {
  const c = loadCapture(process.argv[2]);
  const by = {};
  for (const e of c.events) { by[e.stage] ??= {}; by[e.stage][e.kind] = (by[e.stage][e.kind] ?? 0) + 1; }
  console.log(JSON.stringify({ parts: c.parts, timeline: c.timeline.length, realS: (c.realEnd - c.realStart) / 1000, by,
    spans: stageSpans(c.events).map((s) => ({ ...s, s: (s.to - s.from) / 1000 })) }, null, 1));
}
