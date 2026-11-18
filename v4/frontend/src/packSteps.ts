// How the parts were packed, one part at a time (docs/agent/live/PACKING-STEPS-BRIEF.md). Pure helpers shared by the
// live view's step-through and the story's placing step: the steps of the walk (one per part in the decoder's order,
// then the centre-of-mass shift when there was one), where each part was when it went in, the plain sentence on why
// it went there, and the used length against the room's length. Everything comes from get_steps (t2s-steps/1); a
// record from before the placement facts (no `why`) still steps through, with the frame's own note and no length bar.
import type { GetStepsOut, RunPart, StepFrame, Vec3 } from './types';
import { humanize } from './model';

export type Box = { min: Vec3; max: Vec3 };

/** 'Xiphos (Epiq Solutions) Q7 processor card (flight model Q7S)' -> 'Xiphos Q7 processor card', as the sentences name
 * parts (engine/why.py short_name). */
export function shortName(name: string): string {
  const s = name.replace(/\s*\([^()]*\)/g, '').replace(/\s+/g, ' ').trim();
  return s || name;
}

/** Steps in the walk: every part, plus one for the centre-of-mass shift when the packer made one. */
export function packCount(s: GetStepsOut): number {
  return s.placement.frames.length + (s.placement.shift ? 1 : 0);
}

/** True when step k is the centre-of-mass shift after the last part. */
export const isShiftStep = (s: GetStepsOut, k: number) => !!s.placement.shift && k >= s.placement.frames.length;

/** The counter over the stage: "Part 4 of 6", then "After the last part". */
export function packLabel(s: GetStepsOut, k: number): string {
  const n = s.placement.frames.length;
  return isShiftStep(s, k) ? 'After the last part' : `Part ${Math.min(k, n - 1) + 1} of ${n}`;
}

/** Where the decoder put the part (before any centre-of-mass shift), or its recorded pose when the record is older. */
export function decodedBox(f: StepFrame): Box {
  return f.why ? { min: f.why.decoded_min_mm, max: f.why.decoded_max_mm } : { min: f.pose.world_min_mm, max: f.pose.world_max_mm };
}
/** Where the part sits in the final layout. */
export const finalBox = (f: StepFrame): Box => ({ min: f.pose.world_min_mm, max: f.pose.world_max_mm });

/** The plain sentence for one part going in: the recorded facts' sentence, or the frame's own note for an older record
 * (its part ids turned into names, its coordinates kept). */
export function whySentence(f: StepFrame, parts: RunPart[]): string {
  if (f.why?.sentence) return f.why.sentence;
  return humanize(f.note.replace(/^\w+ of \d+\. /, ''), parts);
}

export interface UsedLength { value: number; before: number | null; limit: number }
/** The used length after step k, against the room's length: null for an older record, which does not have it, and on
 * the shift step, where the parts have moved off the bottom end plate and the length the packer kept short no longer
 * reads from it. */
export function usedLength(s: GetStepsOut, k: number): UsedLength | null {
  if (isShiftStep(s, k)) return null;
  const fs = s.placement.frames;
  const f = fs[Math.min(k, fs.length - 1)];
  if (!f?.why) return null;
  return { value: f.why.length_mm, before: f.why.length_before_mm, limit: f.why.limit_mm };
}

/** "212.0" style millimetres, one decimal, as the sentence gives them. */
export const mm1 = (x: number) => x.toFixed(1);

/** The facts behind step k as the get_steps answer has them, for the code panel: the frame's part, its recorded pose
 * and its facts (or the shift), trimmed to what the step shows. */
export function stepJson(s: GetStepsOut, k: number): string {
  if (isShiftStep(s, k)) return JSON.stringify({ shift: s.placement.shift }, null, 2);
  const f = s.placement.frames[Math.min(k, s.placement.frames.length - 1)];
  if (!f) return '{}';
  const w = f.why;
  const out: Record<string, unknown> = { part_id: f.part_id, orient: f.pose.orient, world_min_mm: f.pose.world_min_mm, world_max_mm: f.pose.world_max_mm };
  if (w) {
    Object.assign(out, {
      decoded_min_mm: w.decoded_min_mm, decoded_max_mm: w.decoded_max_mm,
      touches: w.touches.map((t) => `${t.side} ${t.name}`), turned: w.turned,
      bracket: w.bracket ? w.bracket.how : null, length_mm: w.length_mm, limit_mm: w.limit_mm,
    });
  } else out.note = f.note;
  return JSON.stringify(out, null, 2);
}
