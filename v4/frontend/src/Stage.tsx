import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { Edges, GizmoHelper, GizmoViewport, Line, OrbitControls } from '@react-three/drei';
import { useEffect, useMemo, useRef } from 'react';
import type { OrbitControls as OrbitControlsImpl } from 'three-stdlib';
import * as THREE from 'three';
import type { Envelope, RunPart, VariantRecord } from './types';
import {
  OVERLAP_RED, TOO_CLOSE_AMBER, envelopeLine, explodedOffset, pairMarks, railBoxes, subColor, type ViewName,
} from './model';

const DIRS: Record<ViewName, [number, number, number]> = {
  angled: [330, -400, 250], front: [0, -1, 0], side: [1, 0, 0], top: [0, -0.0001, 1],
};
/** How far the exploded view pushes each part out, as a share of its distance from the centre. */
export const EXPLODE_K = 0.75;

export interface Layers { exploded: boolean; rails: boolean; comBox: boolean }

interface Props {
  variant: VariantRecord; env: Envelope; parts: RunPart[];
  highlight: string[]; overlap: boolean; selected: string[];
  /** Subsystem keys whose parts stay lit while the others dim (a legend entry pressed); empty for none. */
  isolate: string[];
  layers: Layers;
  onPart: (id: string | null) => void; onHover: (id: string | null) => void;
  onZoom: (z: number) => void; ctrlRef: React.MutableRefObject<OrbitControlsImpl | null>;
  view: { name: ViewName; n: number };
}

const reducedMotion = () => typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

// Points the camera along the chosen view and fits the envelope (or the exploded spread), leaving room for overlays.
function Rig({ env, view, onZoom, spread }: { env: Envelope; view: Props['view']; onZoom: (z: number) => void; spread: number }) {
  const camera = useThree((s) => s.camera) as THREE.OrthographicCamera;
  const controls = useThree((s) => s.controls) as unknown as { target: THREE.Vector3; update: () => void } | null;
  const size = useThree((s) => s.size);
  useEffect(() => {
    const [ex, ey, ez] = env.envelope_mm;
    const d = new THREE.Vector3(...DIRS[view.name]).normalize().multiplyScalar(900);
    camera.position.copy(d);
    camera.up.set(0, 0, 1);
    camera.lookAt(0, 0, 0);
    // Wide stages carry chips and the legend over the canvas; on a phone they sit outside it, so less room is kept.
    const compact = size.width < 600;
    const room = { w: Math.max(size.width - (compact ? 90 : 40), 120), h: Math.max(size.height - (compact ? 44 : 150), 120) };
    const [w, h] = view.name === 'angled' ? [ex * 2.1, ez * 0.62 + ex * 0.9]
      : view.name === 'front' ? [ex * 1.15, ez * 1.08] : view.name === 'side' ? [ey * 1.15, ez * 1.08] : [ex * 1.2, ey * 1.2];
    camera.zoom = Math.min(room.h / h, room.w / w) / spread;
    camera.updateProjectionMatrix();
    controls?.target.set(0, 0, 0);
    controls?.update();
    onZoom(camera.zoom);
  }, [camera, controls, size.width, size.height, env, view, onZoom, spread]);
  return null;
}

/** Eases the exploded share k toward its target each frame (at once under reduced motion). Parts read it. */
function Exploder({ target, k }: { target: number; k: React.MutableRefObject<number> }) {
  useFrame((_, dt) => {
    if (reducedMotion()) { k.current = target; return; }
    const d = target - k.current;
    k.current = Math.abs(d) < 1e-3 ? target : k.current + d * Math.min(1, dt * 7);
  });
  return null;
}

type BoxState = 'normal' | 'dim' | 'lit' | 'picked';
function Box({ p, color, state, overlap, mark, k, onPick, onHover }: {
  p: { id: string; min: number[]; max: number[] }; color: string; state: BoxState; overlap: boolean;
  /** Outline of a part in a failed pair: red for OVERLAP, amber for closer than the rule. */
  mark: 'overlap' | 'close' | null;
  k: React.MutableRefObject<number>; onPick: () => void; onHover: (on: boolean) => void;
}) {
  const ref = useRef<THREE.Mesh>(null);
  const size: [number, number, number] = [p.max[0] - p.min[0], p.max[1] - p.min[1], p.max[2] - p.min[2]];
  const pos: [number, number, number] = [(p.max[0] + p.min[0]) / 2, (p.max[1] + p.min[1]) / 2, (p.max[2] + p.min[2]) / 2];
  useFrame(() => {
    const o = explodedOffset(p, k.current);
    ref.current?.position.set(pos[0] + o[0], pos[1] + o[1], pos[2] + o[2]);
  });
  const dim = state === 'dim';
  const on = state === 'lit' || state === 'picked';
  const fill = on && overlap ? OVERLAP_RED : color;
  const edge = on ? '#3d55c4' : mark === 'overlap' ? OVERLAP_RED : mark === 'close' ? TOO_CLOSE_AMBER : dim ? '#c9bfae' : '#18213d';
  return (
    <mesh ref={ref} position={pos}
      onClick={(e) => { e.stopPropagation(); onPick(); }}
      onPointerOver={(e) => { e.stopPropagation(); onHover(true); document.body.style.cursor = 'pointer'; }}
      onPointerOut={() => { onHover(false); document.body.style.cursor = ''; }}>
      <boxGeometry args={size} />
      {/* keyed on dim: three.js only picks up a change of `transparent` on a fresh material */}
      <meshStandardMaterial key={dim ? 'dim' : 'solid'} color={fill} roughness={0.55} metalness={0.05} transparent={dim} opacity={dim ? 0.14 : 1}
        depthWrite={!dim} emissive={fill} emissiveIntensity={on ? 0.38 : 0} />
      <Edges color={edge} lineWidth={on || mark ? 2.2 : 1} />
    </mesh>
  );
}

// Centre of mass of the packed parts: a white dot with three short cross lines, drawn on top of the parts.
function CoM({ at, size }: { at: [number, number, number]; size: number }) {
  const l = size * 2.4;
  return (
    <group position={at} renderOrder={10}>
      <mesh renderOrder={10}><sphereGeometry args={[size, 20, 14]} /><meshBasicMaterial color="#18213d" depthTest={false} /></mesh>
      <mesh renderOrder={9}><sphereGeometry args={[size * 1.7, 20, 14]} /><meshBasicMaterial color="#f7efe0" depthTest={false} /></mesh>
      {([[l, 0, 0], [0, l, 0], [0, 0, l]] as [number, number, number][]).map((d, i) => (
        <Line key={i} points={[[-d[0], -d[1], -d[2]], d]} color="#18213d" lineWidth={1.4} depthTest={false} renderOrder={11} />
      ))}
    </group>
  );
}

/** Keeps each measure label (a plain DOM element over the canvas) on its 3D point: projects the points every frame
 * and moves the elements directly, with no React render, and hides a label whose point is off the canvas. */
function Projector({ points, els }: { points: [number, number, number][]; els: React.MutableRefObject<(HTMLElement | null)[]> }) {
  const camera = useThree((s) => s.camera);
  const size = useThree((s) => s.size);
  const v = useMemo(() => new THREE.Vector3(), []);
  useFrame(() => {
    points.forEach((p, i) => {
      const el = els.current[i];
      if (!el) return;
      v.set(...p).project(camera);
      const x = (v.x + 1) / 2 * size.width; const y = (1 - v.y) / 2 * size.height;
      const off = x < 0 || y < 0 || x > size.width || y > size.height;
      el.style.transform = `translate(-50%, -50%) translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`;
      el.style.visibility = off ? 'hidden' : 'visible';
    });
  });
  return null;
}

/** The twelve edges of a box centred on the origin with half-widths h. */
function boxEdges(h: readonly number[]): [number, number, number][][] {
  const c = (a: number, b: number, d: number): [number, number, number] => [a * h[0], b * h[1], d * h[2]];
  const out: [number, number, number][][] = [];
  for (const a of [-1, 1]) for (const b of [-1, 1]) { out.push([c(a, b, -1), c(a, b, 1)]); out.push([c(-1, a, b), c(1, a, b)]); out.push([c(a, -1, b), c(a, 1, b)]); }
  return out;
}

export default function Stage({ variant, env, parts, highlight, overlap, selected, isolate, layers, onPart, onHover, onZoom, ctrlRef, view }: Props) {
  const boxes = useMemo(() => variant.placements.map((p) => {
    const part = parts.find((x) => x.part_id === p.part_id);
    return { id: p.part_id, min: p.world_min_mm, max: p.world_max_mm, color: subColor(part?.subsystem), sub: part?.subsystem ?? null };
  }), [variant, parts]);
  const marks = useMemo(() => pairMarks(variant.pairs, new Map(boxes.map((b) => [b.id, b]))), [variant, boxes]);
  const marked = useMemo(() => {
    const m = new Map<string, 'overlap' | 'close'>();
    for (const x of marks) for (const id of [x.a, x.b]) if (x.overlap || !m.has(id)) m.set(id, x.overlap ? 'overlap' : 'close');
    return m;
  }, [marks]);
  const rails = useMemo(() => railBoxes(env.envelope_mm), [env]);
  const k = useRef(layers.exploded ? EXPLODE_K : 0);
  const lit = new Set(highlight);
  const picked = new Set(selected);
  const iso = new Set(isolate);
  const anyLit = lit.size > 0 || picked.size > 0;
  const line = envelopeLine(variant.certified);
  const outline = useMemo(() => boxEdges(env.envelope_mm.map((v) => v / 2)), [env]);
  // a custom container is a plain box: no rails, and a centre-of-mass box only when the brief gives one
  const comBox = useMemo(() => (env.com_box_mm ? boxEdges(env.com_box_mm) : []), [env]);
  const plainBox = !!env.container;
  const com = variant.metrics?.com_mm;
  const [sx, sy] = env.envelope_mm;
  const shownMarks = layers.exploded ? [] : marks.slice(0, 4);
  const labelEls = useRef<(HTMLElement | null)[]>([]);
  const labelAt = useMemo(() => shownMarks.map((x) => x.from.map((v, i) => (v + x.to[i]) / 2) as [number, number, number]), [shownMarks]);

  return (
    <>
    <Canvas orthographic camera={{ position: DIRS.angled, up: [0, 0, 1], zoom: 1, near: -2000, far: 4000 }}
      gl={{ antialias: true, alpha: true }} dpr={[1, 2]} onPointerMissed={() => onPart(null)}
      aria-label="3D view of the layout" style={{ touchAction: 'none' }}>
      <Exploder target={layers.exploded ? EXPLODE_K : 0} k={k} />
      <Rig env={env} view={view} onZoom={onZoom} spread={layers.exploded ? 1 + EXPLODE_K * 0.8 : 1} />
      <ambientLight intensity={0.85} />
      <directionalLight position={[-300, -200, 500]} intensity={2.1} color="#e8ecff" />
      <directionalLight position={[300, 300, 100]} intensity={0.55} />
      {boxes.map((b) => {
        const state: BoxState = picked.has(b.id) ? 'picked' : lit.has(b.id) ? 'lit'
          : anyLit || (iso.size > 0 && !iso.has(b.sub ?? '')) ? 'dim' : 'normal';
        return <Box key={b.id} p={b} color={b.color} state={state} overlap={overlap && lit.has(b.id)} mark={marked.get(b.id) ?? null} k={k}
          onPick={() => onPart(b.id)} onHover={(o) => onHover(o ? b.id : null)} />;
      })}
      {/* measure lines and their labels only in place: in the exploded view the distances are not to scale */}
      {shownMarks.map((x) => (
        <Line key={`${x.a}|${x.b}`} points={[x.from, x.to]} color={x.overlap ? OVERLAP_RED : TOO_CLOSE_AMBER} lineWidth={2.4} depthTest={false} renderOrder={12} />
      ))}
      <Projector points={labelAt} els={labelEls} />
      {com && <CoM at={com} size={Math.max(sx, sy) * 0.028} />}
      {layers.comBox && comBox.map((pr, i) => (
        <Line key={`cb${i}`} points={pr} color="#1f519b" lineWidth={1} dashed dashSize={4} gapSize={4} transparent opacity={0.75} />
      ))}
      {layers.rails && !plainBox && rails.map((r, i) => (
        <mesh key={`r${i}`} position={[(r.min[0] + r.max[0]) / 2, (r.min[1] + r.max[1]) / 2, 0]} raycast={() => null}>
          <boxGeometry args={[r.max[0] - r.min[0], r.max[1] - r.min[1], r.max[2] - r.min[2]]} />
          <meshStandardMaterial color="#8e8e93" transparent opacity={0.28} depthWrite={false} roughness={0.7} />
        </mesh>
      ))}
      {outline.map((pr, i) => (
        <Line key={i} points={pr} color={line.color} lineWidth={1.4} dashed={line.dashed} dashSize={9} gapSize={6} transparent opacity={0.9} />
      ))}
      <OrbitControls ref={ctrlRef as never} makeDefault enableDamping={false} enablePan={false} minZoom={0.2} maxZoom={12}
        onChange={() => { const c = ctrlRef.current as unknown as { object: THREE.OrthographicCamera } | null; if (c) onZoom(c.object.zoom); }} />
      <GizmoHelper alignment="bottom-right" margin={[52, 52]}>
        <GizmoViewport axisColors={['#5b5f6b', '#5b5f6b', '#5b5f6b']} labelColor="#f7efe0" axisHeadScale={1.15}
          font="700 22px ui-sans-serif, -apple-system, 'Segoe UI', Roboto, sans-serif" hideNegativeAxes />
      </GizmoHelper>
    </Canvas>
    <div className="measures" aria-hidden="true">
      {shownMarks.map((x, i) => (
        <span key={`${x.a}|${x.b}`} ref={(el) => { labelEls.current[i] = el; }} className={`measure${x.overlap ? ' measure-overlap' : ''}`} style={{ visibility: 'hidden' }}>{x.label}</span>
      ))}
    </div>
    </>
  );
}
