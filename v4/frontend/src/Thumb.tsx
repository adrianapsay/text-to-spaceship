import type { Envelope, Placement, RunPart, VariantRecord } from './types';
import { envelopeLine, subColor } from './model';

// Side view of a variant (long axis across), the same subsystem colours and enclosure line as the stage.
export function Thumb({ v, env, parts }: { v: VariantRecord; env: Envelope; parts: RunPart[] }) {
  const [ex, , ez] = env.envelope_mm;
  const sub = (p: Placement) => parts.find((x) => x.part_id === p.part_id)?.subsystem;
  const line = envelopeLine(v.certified);
  const pad = 2;
  return (
    <svg className="thumb" viewBox={`${-pad} ${-pad} ${ez + pad * 2} ${ex + pad * 2}`} aria-hidden="true" preserveAspectRatio="xMidYMid meet" data-dashed={line.dashed}>
      <rect x={0} y={0} width={ez} height={ex} rx={3} fill="none" stroke={line.color} strokeWidth={3} strokeDasharray={line.dash} />
      {v.placements.map((p) => (
        <rect key={p.part_id} x={p.world_min_mm[2] - env.lo_mm[2]} y={p.world_min_mm[0] - env.lo_mm[0]}
          width={p.world_max_mm[2] - p.world_min_mm[2]} height={p.world_max_mm[0] - p.world_min_mm[0]}
          fill={subColor(sub(p))} fillOpacity={0.88} stroke="#18213d" strokeWidth={1.5} />
      ))}
    </svg>
  );
}
