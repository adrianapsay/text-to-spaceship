// The story's 3D stage: an orthographic isometric drawing on paper (docs/agent/04-story-design.md section 2, "3D
// drawing"). It draws one Scene from story.ts, moves parts toward their targets (the recorded poses; the travel in
// between is drawn for the eye), and every frame projects the callout anchors and label points to the screen, with an
// occlusion test, so the DOM callouts can follow the model as it turns.
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { ContactShadows, Edges, Line, OrbitControls } from '@react-three/drei';
import { useEffect, useMemo, useRef, useState } from 'react';
import { STLLoader, type OrbitControls as OrbitControlsImpl } from 'three-stdlib';
import * as THREE from 'three';
import type { Envelope, Vec3 } from './types';
import { ACCENT, CURRENT, CURRENT_EDGE, INK, RAIL_MM, ROTATIONS, SPACE, STATUS_HEX, paperSub, roomMm, type Anchor, type PartKind, type Scene, type SceneBox } from './story';
import { mix, shade } from './IsoSvg';

/** The isometric view direction (towards the camera) and the screen's right and up vectors in world space. */
export const ISO_DIR = new THREE.Vector3(1, -1, 1).normalize();
const RIGHT = new THREE.Vector3(1, 1, 0).normalize();
const UP = new THREE.Vector3(-1, 1, 2).normalize();

export interface Projected { x: number; y: number; on: boolean }
export interface StageBus {
  anchors: Anchor[];
  points: Vec3[];
  onFrame?: (anchors: Projected[], points: Projected[], size: { w: number; h: number }) => void;
}

interface Props {
  scene: Scene; env: Envelope; bus: React.MutableRefObject<StageBus>;
  ctrlRef: React.MutableRefObject<OrbitControlsImpl | null>;
  /** Bumped to return to the isometric view and refit. */
  resetN: number;
  /** Pixels kept free at the top of the stage for notes and the search chart. */
  reserveTop: number;
  reduced: boolean;
  compact: boolean;
  onZoom?: (pxPerMm: number) => void;
  /** Pixels kept free on the left of the stage (step 6 puts the variants grid there). */
  insetLeft?: number;
  /** Someone clicked a part on the model. */
  onPick?: (id: string) => void;
  /** Pixels kept free above and below the model instead of the story's defaults (the live view lets the model fill
   * more of the stage height, as Arduino's board does). */
  pad?: { top: number; foot: number };
}

type Box = { min: Vec3; max: Vec3 };
const boxCorners = (b: Box) => {
  const out: THREE.Vector3[] = [];
  for (const x of [b.min[0], b.max[0]]) for (const y of [b.min[1], b.max[1]]) for (const z of [b.min[2], b.max[2]]) out.push(new THREE.Vector3(x, y, z));
  return out;
};

/** Points the camera along the isometric direction and fits the content so the model is the one focal point: the frame
 * (or the frame and the parts waiting beside it) fills the stage between the callout columns, about 56 px under the top
 * and clear of the toolbar at the foot. */
function Rig({ scene, env, resetN, compact, reserveTop, onZoom, insetLeft = 0, pad }: { scene: Scene; env: Envelope; resetN: number; compact: boolean; reserveTop: number; onZoom?: (z: number) => void; insetLeft?: number; pad?: { top: number; foot: number } }) {
  const camera = useThree((s) => s.camera) as THREE.OrthographicCamera;
  const controls = useThree((s) => s.controls) as unknown as { target: THREE.Vector3; update: () => void } | null;
  const size = useThree((s) => s.size);
  const fitted = useRef(false);
  const lastReset = useRef(resetN);
  const ease = useRef<{ fromT: THREE.Vector3; fromZ: number; toT: THREE.Vector3; toZ: number; k: number } | null>(null);
  const place = (target: THREE.Vector3, zoom: number) => {
    camera.position.copy(target.clone().add(ISO_DIR.clone().multiplyScalar(1500)));
    camera.up.set(0, 0, 1);
    camera.zoom = zoom;
    camera.lookAt(target);
    camera.updateProjectionMatrix();
    if (controls) { controls.target.copy(target); controls.update(); }
    onZoom?.(zoom);
  };
  const benchKey = scene.fitBoxes ? `fixed:${scene.fitBoxes.map((b) => b.min.join(',')).join('|')}`
    : scene.fit === 'bench' ? scene.boxes.map((b) => `${b.id}:${b.min.join(',')}`).join('|') : 'frame';
  useEffect(() => {
    const h = env.envelope_mm.map((v) => v / 2) as Vec3;
    const pts = boxCorners({ min: [-h[0], -h[1], -h[2]], max: h });
    if (scene.fitBoxes) for (const b of scene.fitBoxes) pts.push(...boxCorners(b));
    else if (scene.fit === 'bench') for (const b of scene.boxes) pts.push(...boxCorners(b));
    const rs = pts.map((p) => p.dot(RIGHT)); const us = pts.map((p) => p.dot(UP));
    const r0 = Math.min(...rs); const r1 = Math.max(...rs); const u0 = Math.min(...us); const u1 = Math.max(...us);
    const w = r1 - r0; const hh = u1 - u0;
    const W = Math.max(size.width, 120); const H = Math.max(size.height, 120);
    // The model keeps clear of the callout card columns, the note at the top and the toolbar at the foot.
    const side = compact ? 22 : Math.min(250, W * 0.24); const top = compact ? 16 : pad ? pad.top : Math.max(56, reserveTop); const foot = compact ? 16 : pad ? pad.foot : 108;
    const left = !compact && insetLeft ? insetLeft + 24 : side; const right = !compact && insetLeft ? 40 : side;
    const aw = Math.max(80, W - left - right); const ah = Math.max(80, H - top - foot);
    const zoom = Math.min(aw / w, ah / hh);
    const dy = (top + (H - foot)) / 2 - H / 2; // where the free area's centre sits, below the canvas centre
    const dx = (left - right) / 2; // and to the right of it
    const cr = (r0 + r1) / 2 - dx / zoom; const cu = (u0 + u1) / 2 + dy / zoom;
    const target = RIGHT.clone().multiplyScalar(cr).add(UP.clone().multiplyScalar(cu));
    // the first fit is immediate; a refit eases over 0.8 s (a step that brings parts in from beside the frame, or
    // spreads them out, moves the camera with them instead of jumping)
    if (!fitted.current || resetN !== lastReset.current) {
      fitted.current = true; lastReset.current = resetN; ease.current = null;
      place(target, zoom);
    } else {
      ease.current = { fromT: (controls?.target ?? target).clone(), fromZ: camera.zoom, toT: target, toZ: zoom, k: 0 };
    }
    // benchKey stands for the boxes the fit depends on, so a part moving inside the frame does not refit.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [camera, controls, size.width, size.height, env, scene.fit, benchKey, resetN, compact, reserveTop, onZoom, insetLeft, pad?.top, pad?.foot]);
  useFrame((_, dt) => {
    const e = ease.current;
    if (!e) return;
    e.k = Math.min(1, e.k + dt / 0.8);
    const s = 1 - Math.pow(1 - e.k, 3);
    place(e.fromT.clone().lerp(e.toT, s), e.fromZ + (e.toZ - e.fromZ) * s);
    if (e.k >= 1) ease.current = null;
  });
  return null;
}

/** A 45 degree hatch texture (Must avoid, and overlaps in the error colour), repeated every `pitch` mm on each face. */
function hatchMaterials(size: Vec3, color: string, pitch = 6): THREE.MeshBasicMaterial[] {
  const tex = (() => {
    const c = document.createElement('canvas'); c.width = 64; c.height = 64;
    const g = c.getContext('2d')!;
    g.fillStyle = 'rgba(255,255,255,0)'; g.fillRect(0, 0, 64, 64);
    g.strokeStyle = color; g.globalAlpha = 0.8; g.lineWidth = 6;
    for (let i = -64; i <= 128; i += 64) { g.beginPath(); g.moveTo(i, 64); g.lineTo(i + 64, 0); g.stroke(); }
    const t = new THREE.CanvasTexture(c); t.wrapS = THREE.RepeatWrapping; t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.SRGBColorSpace;
    return t;
  })();
  const [w, h, d] = size;
  const rep: [number, number][] = [[d, h], [d, h], [w, d], [w, d], [w, h], [w, h]];
  return rep.map(([u, v]) => {
    const t = tex.clone(); t.needsUpdate = true; t.repeat.set(u / pitch, v / pitch);
    return new THREE.MeshBasicMaterial({ map: t, transparent: true, depthWrite: false, side: THREE.DoubleSide });
  });
}

const easeOut = (t: number) => 1 - (1 - t) ** 3;

type Registry = Map<string, { mesh: THREE.Mesh; box: () => Box }>;

/** STL files, loaded once each and centred on their own bounding box (V4 places a part by its centred file box). */
const stlCache = new Map<string, Promise<THREE.BufferGeometry | null>>();
function loadStl(url: string): Promise<THREE.BufferGeometry | null> {
  let p = stlCache.get(url);
  if (!p) {
    p = fetch(url).then((r) => (r.ok ? r.arrayBuffer() : null)).then((buf) => {
      if (!buf) return null;
      const g = new STLLoader().parse(buf);
      g.center(); g.computeVertexNormals();
      return g;
    }).catch(() => null);
    stlCache.set(url, p);
  }
  return p;
}
function useStl(url: string | null | undefined): THREE.BufferGeometry | null {
  const [g, setG] = useState<THREE.BufferGeometry | null>(null);
  useEffect(() => {
    if (!url) { setG(null); return; }
    let on = true;
    loadStl(url).then((x) => { if (on) setG(x); });
    return () => { on = false; };
  }, [url]);
  return g;
}
/** The pose's rotation (V3's ROTATIONS, row-major, world = R x file) as a quaternion. */
function orientQuat(orient: number | undefined): THREE.Quaternion {
  const R = ROTATIONS[orient ?? 0] ?? ROTATIONS[0];
  const m = new THREE.Matrix4().set(R[0], R[1], R[2], 0, R[3], R[4], R[5], 0, R[6], R[7], R[8], 0, 0, 0, 0, 1);
  return new THREE.Quaternion().setFromRotationMatrix(m);
}

/** One part: its own STL mesh where the run has one, else a matte box (a simplified shape), in its subsystem colour,
 * easing from where it is to its target box. A click on it picks it. */
/** Step 5: a heavier ink outline on the part that moved, held a moment and then faded, so the eye finds the one change
 * (under reduced motion it stays, lighter). */
function FlashEdges({ threshold, reduced }: { threshold?: number; reduced: boolean }) {
  const ref = useRef<{ material: THREE.Material & { opacity: number } } | null>(null);
  const t = useRef(0);
  useFrame((_, dt) => {
    t.current += dt;
    const o = reduced ? 0.7 : t.current < 0.5 ? 1 : Math.max(0, 1 - (t.current - 0.5) / 1.2);
    if (ref.current?.material) { ref.current.material.transparent = true; ref.current.material.opacity = o; }
  });
  return <Edges ref={ref as never} threshold={threshold} color={INK} lineWidth={2.75} transparent opacity={1} renderOrder={23} />;
}

// ---------------------------------------------------------------------------------------------- part forms
/** Neutral tones for the details of a simplified part (chips, lens glass, connector), so colour stays the subsystem's. */
const DETAIL_DARK = '#2c3242';
const DETAIL_LIGHT = '#e4dccb';
type V3 = [number, number, number];
interface Piece { kind: 'box' | 'cyl'; at: V3; size: V3; axis?: 0 | 1 | 2; tone: 'body' | 'dark' | 'light' | 'deep' }

/** The pieces of a simplified part, in mm about the part's box centre, sized to the box d (world axes). Every piece
 * stays inside the box, so what is drawn never claims more room than the catalog size the checks used. */
export function formPieces(kind: PartKind, d: V3): Piece[] {
  const ax = [0, 1, 2].sort((a, b) => d[a] - d[b]) as [0 | 1 | 2, 0 | 1 | 2, 0 | 1 | 2]; // thinnest, middle, longest
  const [t, m, l] = ax;
  const put = (o: Partial<Record<0 | 1 | 2, number>>, s: Partial<Record<0 | 1 | 2, number>>): { at: V3; size: V3 } => {
    const at: V3 = [0, 0, 0]; const size: V3 = [d[0], d[1], d[2]];
    for (const k of [0, 1, 2] as const) { if (s[k] != null) size[k] = s[k]!; if (o[k] != null) at[k] = o[k]!; }
    return { at, size };
  };
  const lo = (k: 0 | 1 | 2, len: number) => -d[k] / 2 + len / 2;
  const hi = (k: 0 | 1 | 2, len: number) => d[k] / 2 - len / 2;
  if (kind === 'board') {
    const slab = Math.min(1.6, d[t] * 0.3); const hgt = d[t] - slab;
    const chip = (fm: number, fl: number, w: number, ln: number, hk: number): Piece => {
      const h = Math.max(0.4, hgt * hk);
      return { kind: 'box', tone: 'dark', ...put({ [t]: -d[t] / 2 + slab + h / 2, [m]: fm * d[m], [l]: fl * d[l] }, { [t]: h, [m]: w * d[m], [l]: ln * d[l] }) };
    };
    const pieces: Piece[] = [
      { kind: 'box', tone: 'body', ...put({ [t]: lo(t, slab) }, { [t]: slab }) },
      chip(-0.12, -0.16, 0.38, 0.3, 0.45),
      chip(0.2, 0.22, 0.26, 0.2, 0.8),
      { kind: 'box', tone: 'light', ...put({ [t]: lo(t, slab) + slab / 2 + hgt / 2, [m]: hi(m, d[m] * 0.08) - d[m] * 0.04, [l]: 0 }, { [t]: hgt, [m]: d[m] * 0.08, [l]: d[l] * 0.72 }) },
    ];
    return pieces;
  }
  if (kind === 'battery') {
    const plate = Math.max(0.8, d[l] * 0.06);
    const n = Math.max(1, Math.min(4, Math.floor(d[m] / Math.max(1, d[t]))));
    const dia = Math.min(d[t], d[m] / n) * 0.94;
    const out: Piece[] = [
      { kind: 'box', tone: 'deep', ...put({ [l]: lo(l, plate) }, { [l]: plate }) },
      { kind: 'box', tone: 'deep', ...put({ [l]: hi(l, plate) }, { [l]: plate }) },
    ];
    for (let i = 0; i < n; i += 1) {
      const size: V3 = [0, 0, 0]; size[t] = dia; size[m] = dia; size[l] = d[l] - 2 * plate;
      const at: V3 = [0, 0, 0]; at[m] = -d[m] / 2 + (d[m] / n) * (i + 0.5);
      out.push({ kind: 'cyl', tone: 'body', axis: l, at, size });
    }
    return out;
  }
  if (kind === 'camera') {
    const body = d[l] * 0.62; const dia = Math.min(d[t], d[m]) * 0.74;
    const barrel: V3 = [0, 0, 0]; barrel[t] = dia; barrel[m] = dia; barrel[l] = d[l] - body;
    const glass: V3 = [0, 0, 0]; glass[t] = dia * 0.62; glass[m] = dia * 0.62; glass[l] = Math.min(1.2, (d[l] - body) * 0.2);
    const bAt: V3 = [0, 0, 0]; bAt[l] = hi(l, d[l] - body);
    const gAt: V3 = [0, 0, 0]; gAt[l] = d[l] / 2 - glass[l] / 2 + 0.05;
    return [
      { kind: 'box', tone: 'body', ...put({ [l]: lo(l, body) }, { [l]: body }) },
      { kind: 'cyl', tone: 'deep', axis: l, at: bAt, size: barrel },
      { kind: 'cyl', tone: 'dark', axis: l, at: gAt, size: glass },
    ];
  }
  if (kind === 'wheel') {
    const base = d[t] * 0.34; const dia = Math.min(d[m], d[l]) * 0.86;
    const disc: V3 = [0, 0, 0]; disc[t] = d[t] - base; disc[m] = dia; disc[l] = dia;
    const at: V3 = [0, 0, 0]; at[t] = hi(t, d[t] - base);
    const hub: V3 = [0, 0, 0]; hub[t] = Math.min(0.8, base * 0.3); hub[m] = dia * 0.28; hub[l] = dia * 0.28;
    const hAt: V3 = [0, 0, 0]; hAt[t] = d[t] / 2 - hub[t] / 2 + 0.05;
    return [
      { kind: 'box', tone: 'body', ...put({ [t]: lo(t, base) }, { [t]: base }) },
      { kind: 'cyl', tone: 'deep', axis: t, at, size: disc },
      { kind: 'cyl', tone: 'light', axis: t, at: hAt, size: hub },
    ];
  }
  if (kind === 'plate') {
    return [
      { kind: 'box', tone: 'body', ...put({}, {}) },
      { kind: 'box', tone: 'dark', ...put({ [t]: hi(t, 0.3) + 0.05, [m]: hi(m, d[m] * 0.06) - d[m] * 0.05 }, { [t]: 0.3, [m]: d[m] * 0.06, [l]: d[l] * 0.8 }) },
    ];
  }
  if (kind === 'bracket') {
    const w1 = Math.max(1.5, d[t] * 0.16); const w2 = Math.max(1.5, d[m] * 0.16);
    return [
      { kind: 'box', tone: 'body', ...put({ [t]: lo(t, w1) }, { [t]: w1 }) },
      { kind: 'box', tone: 'body', ...put({ [m]: lo(m, w2) }, { [m]: w2 }) },
    ];
  }
  // a closed box with its lid
  const lid = Math.max(0.6, d[2] * 0.1);
  return [
    { kind: 'box', tone: 'body', ...put({ 2: lo(2, d[2] - lid) }, { 2: d[2] - lid }) },
    { kind: 'box', tone: 'deep', ...put({ 2: hi(2, lid) }, { 0: d[0] * 0.96, 1: d[1] * 0.96, 2: lid }) },
  ];
}

function PartForm({ kind, d, color, edge, faint }: { kind: PartKind; d: V3; color: string; edge: string; faint: boolean }) {
  const pieces = useMemo(() => formPieces(kind, d), [kind, d[0], d[1], d[2]]); // eslint-disable-line react-hooks/exhaustive-deps
  const fill = (tone: Piece['tone']) => (tone === 'body' ? shade(color, 0.08) : tone === 'deep' ? shade(color, -0.12) : tone === 'dark' ? DETAIL_DARK : DETAIL_LIGHT);
  const line = (tone: Piece['tone']) => (tone === 'dark' ? INK : tone === 'light' ? mix(DETAIL_LIGHT, INK, 0.5) : edge);
  return (
    <group>
      {pieces.map((pc, i) => {
        const mat = <meshStandardMaterial color={fill(pc.tone)} roughness={0.85} metalness={0} transparent={faint} opacity={faint ? 0.35 : 1} depthWrite={!faint} />;
        if (pc.kind === 'box') {
          return (
            <mesh key={i} position={pc.at} raycast={() => null}>
              <boxGeometry args={[Math.max(0.05, pc.size[0]), Math.max(0.05, pc.size[1]), Math.max(0.05, pc.size[2])]} />
              {mat}
              <Edges color={line(pc.tone)} lineWidth={1} transparent={faint} opacity={faint ? 0.5 : 1} />
            </mesh>
          );
        }
        const a = pc.axis ?? 2;
        const r = Math.max(0.05, Math.min(...[0, 1, 2].filter((k) => k !== a).map((k) => pc.size[k])) / 2);
        const rot: V3 = a === 0 ? [0, 0, Math.PI / 2] : a === 2 ? [Math.PI / 2, 0, 0] : [0, 0, 0];
        return (
          <mesh key={i} position={pc.at} rotation={rot} raycast={() => null}>
            <cylinderGeometry args={[r, r, Math.max(0.05, pc.size[a]), 28]} />
            {mat}
            <Edges color={line(pc.tone)} lineWidth={1} threshold={20} transparent={faint} opacity={faint ? 0.5 : 1} />
          </mesh>
        );
      })}
    </group>
  );
}

function PartBox({ b, travelS, reg, onPick, reduced }: { b: SceneBox; travelS: number; reg: Registry; onPick?: (id: string) => void; reduced: boolean }) {
  const group = useRef<THREE.Group>(null);
  const boxRef = useRef<THREE.Mesh>(null);
  const stlRef = useRef<THREE.Mesh>(null);
  const cur = useRef<Box>(b.from && travelS > 0 ? { min: [...b.from.min] as Vec3, max: [...b.from.max] as Vec3 } : { min: [...b.min] as Vec3, max: [...b.max] as Vec3 });
  const from = useRef<Box>(cur.current);
  const t = useRef(1);
  const key = `${b.min.join(',')}|${b.max.join(',')}`;
  const geo = useStl(b.stl);
  const quat = useMemo(() => orientQuat(b.orient), [b.orient]);
  useEffect(() => {
    from.current = { min: [...cur.current.min] as Vec3, max: [...cur.current.max] as Vec3 };
    t.current = travelS > 0 ? 0 : 1;
    if (travelS <= 0) cur.current = { min: [...b.min] as Vec3, max: [...b.max] as Vec3 };
    // key stands for b.min and b.max
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, travelS]);
  useEffect(() => {
    const m = geo ? stlRef.current : boxRef.current;
    if (!m) return;
    reg.set(b.id, { mesh: m, box: () => cur.current });
    return () => { reg.delete(b.id); };
  }, [b.id, reg, geo]);
  useFrame((_, dt) => {
    if (t.current < 1) {
      t.current = Math.min(1, t.current + dt / Math.max(travelS, 1e-3));
      const k = easeOut(t.current);
      cur.current = {
        min: [0, 1, 2].map((i) => from.current.min[i] + (b.min[i] - from.current.min[i]) * k) as Vec3,
        max: [0, 1, 2].map((i) => from.current.max[i] + (b.max[i] - from.current.max[i]) * k) as Vec3,
      };
    }
    const g = group.current; if (!g) return;
    const c = cur.current;
    g.position.set((c.min[0] + c.max[0]) / 2, (c.min[1] + c.max[1]) / 2, (c.min[2] + c.max[2]) / 2);
    const m = boxRef.current;
    if (m) m.scale.set(Math.max(0.01, c.max[0] - c.min[0]), Math.max(0.01, c.max[1] - c.min[1]), Math.max(0.01, c.max[2] - c.min[2]));
  });
  const color = b.accent ? ACCENT : b.lit ? CURRENT : paperSub(b.sub);
  const faint = b.state === 'left_out';
  const err = b.edge === 'error';
  const edge = err ? STATUS_HEX.fail : b.lit ? CURRENT_EDGE : mix(color, INK, 0.45);
  const dashed = b.edge === 'dashed' || faint;
  const hatch = useMemo(() => (b.hatch ? hatchMaterials([1, 1, 1], STATUS_HEX.fail, 0.12) : null), [b.hatch]);
  const pick = onPick ? {
    onClick: (e: { stopPropagation: () => void; delta: number }) => { if (e.delta > 4) return; e.stopPropagation(); onPick(b.id); },
    onPointerOver: (e: { stopPropagation: () => void }) => { e.stopPropagation(); document.body.style.cursor = 'pointer'; },
    onPointerOut: () => { document.body.style.cursor = ''; },
  } : {};
  useEffect(() => () => { document.body.style.cursor = ''; }, []);
  const material = <meshStandardMaterial key={faint ? 'faint' : 'solid'} color={shade(color, 0.08)} roughness={0.85} metalness={0} transparent={faint} opacity={faint ? 0.35 : 1} depthWrite={!faint} />;
  // A simplified part with a kind is drawn as its form; a part in an error state or a dashed (not proven) one keeps the
  // plain box, so the story's overlap hatch and dashed outlines read as before.
  const form = !geo && b.kind && !b.hatch && !err && b.edge === 'solid' ? b.kind : null;
  const dims = useMemo<V3>(() => [b.max[0] - b.min[0], b.max[1] - b.min[1], b.max[2] - b.min[2]], [key]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <group ref={group} userData={{ noGhost: !!b.accent }}>
      {form ? (
        <>
          {/* The part's box, unseen: what a click or the callout's occlusion test meets, and the outline that flashes. */}
          <mesh key="hit" ref={boxRef} userData={{ part: b.id }} {...pick}>
            <boxGeometry args={[1, 1, 1]} />
            <meshBasicMaterial transparent opacity={0} depthWrite={false} colorWrite={false} />
            {b.flash && <FlashEdges key={key} reduced={reduced} />}
          </mesh>
          <PartForm kind={form} d={dims} color={color} edge={edge} faint={faint} />
        </>
      ) : geo ? (
        <mesh key="stl" ref={stlRef} geometry={geo} quaternion={quat} userData={{ part: b.id }} {...pick}>
          {material}
          <Edges threshold={28} color={err ? STATUS_HEX.fail : edge} lineWidth={err ? 2 : 1} />
          {b.flash && <FlashEdges key={key} threshold={28} reduced={reduced} />}
        </mesh>
      ) : (
        <mesh key="box" ref={boxRef} userData={{ part: b.id }} {...pick}>
          <boxGeometry args={[1, 1, 1]} />
          {material}
          {!dashed && <Edges color={edge} lineWidth={err ? 2 : 1} />}
          {dashed && <Edges color={faint ? INK : STATUS_HEX.unproven} lineWidth={1.25} dashed dashSize={0.06} gapSize={0.05} transparent opacity={faint ? 0.5 : 1} />}
          {hatch && hatch.map((mat, i) => <mesh key={i} scale={1.002} material={mat} raycast={() => null}><boxGeometry args={[1, 1, 1]} /></mesh>)}
          {b.flash && <FlashEdges key={key} reduced={reduced} />}
        </mesh>
      )}
    </group>
  );
}

/** The twelve edges of a box as line segment pairs. */
function edgePairs(b: Box): [Vec3, Vec3][] {
  const [x0, y0, z0] = b.min; const [x1, y1, z1] = b.max;
  const P = (x: number, y: number, z: number): Vec3 => [x, y, z];
  const out: [Vec3, Vec3][] = [];
  for (const y of [y0, y1]) for (const z of [z0, z1]) out.push([P(x0, y, z), P(x1, y, z)]);
  for (const x of [x0, x1]) for (const z of [z0, z1]) out.push([P(x, y0, z), P(x, y1, z)]);
  for (const x of [x0, x1]) for (const y of [y0, y1]) out.push([P(x, y, z0), P(x, y, z1)]);
  return out;
}
const flat = (pairs: [Vec3, Vec3][]) => pairs.flatMap(([a, b]) => [a, b]);

/** A finished layout's mounts and harness channel (get_variant hardware). Each mount is a plate filling the space
 * between its part and the wall, with its screw heads on the wall side; the channel kept free for the cables is a
 * faint strip with a dashed outline. They fade in once the layout is drawn, and stand out (stronger colour and
 * outline, the parts around them see-through, GhostParts) while a stage about them is open, easing between the two. */
const MOUNT = '#c3c6c9';
const MOUNT_EDGE = '#3d4756';
const MOUNT_LIT = '#6f86a3';
/** Cables at rest: a dark wire colour, quiet until a step is about them. */
const CABLE = '#4a4440';
function HardwareLayer({ hw, reduced }: { hw: NonNullable<Scene['hardware']>; reduced: boolean }) {
  const mats = useMemo(() => ({
    plate: new THREE.MeshStandardMaterial({ color: MOUNT, roughness: 0.85, metalness: 0.1, transparent: true, opacity: 0 }),
    screw: new THREE.MeshStandardMaterial({ color: INK, roughness: 0.5, metalness: 0.4, transparent: true, opacity: 0 }),
    channel: new THREE.MeshStandardMaterial({ color: '#b8ad99', roughness: 1, metalness: 0, transparent: true, opacity: 0, depthWrite: false }),
    cable: new THREE.MeshStandardMaterial({ color: CABLE, roughness: 0.6, metalness: 0.05, transparent: true, opacity: 0 }),
  }), []);
  const lines = useRef<{ material: { opacity: number; color: THREE.Color } }[]>([]);
  const t = useRef({ k: reduced ? 1 : 0, f: hw.focus ? 1 : 0 });
  const base = useMemo(() => ({ plate: new THREE.Color(MOUNT), edge: new THREE.Color(MOUNT_EDGE), lit: new THREE.Color(hw.accent ? ACCENT : MOUNT_LIT), cable: new THREE.Color(CABLE), litEdge: new THREE.Color(hw.accent ? '#7a3110' : INK) }), [hw.accent]);
  useFrame((_, dt) => {
    const s = t.current;
    s.k = reduced ? 1 : Math.min(1, s.k + dt / 0.7);
    const goal = hw.focus ? 1 : 0;
    s.f = reduced ? goal : s.f + (goal - s.f) * Math.min(1, dt * 6);
    const e = 1 - Math.pow(1 - s.k, 3);
    mats.plate.opacity = (0.55 + 0.4 * s.f) * e;   // quiet until a step is about the mounts
    mats.plate.color.copy(base.plate).lerp(base.lit, s.f);
    mats.screw.opacity = e;
    mats.channel.opacity = (0.16 + 0.14 * s.f) * e;
    mats.cable.opacity = (0.5 + 0.5 * s.f) * e;
    mats.cable.color.copy(base.cable).lerp(base.lit, s.f);
    for (const l of lines.current) if (l?.material) { l.material.opacity = (0.35 + 0.55 * s.f) * e; l.material.color.copy(base.edge).lerp(base.litEdge, s.f); }
  });
  useEffect(() => () => { mats.plate.dispose(); mats.screw.dispose(); mats.channel.dispose(); mats.cable.dispose(); }, [mats]);
  let li = 0;
  const lineRef = () => { const i = li++; return (r: unknown) => { lines.current[i] = r as never; }; };
  return (
    <group>
      {hw.items.map((h) => {
        const c: Vec3 = [0, 1, 2].map((k) => (h.min_mm[k] + h.max_mm[k]) / 2) as Vec3;
        const size: Vec3 = [0, 1, 2].map((k) => Math.max(0.6, h.max_mm[k] - h.min_mm[k])) as Vec3;
        if (h.kind === 'cable') return (h.path_mm?.length ?? 0) > 1 ? <Cable key={h.id} pts={h.path_mm as Vec3[]} material={mats.cable} /> : null;
        const edges = flat(edgePairs({ min: h.min_mm, max: h.max_mm }));
        if (h.kind === 'harness') {
          return (
            <group key={h.id}>
              <mesh position={c} material={mats.channel} raycast={() => null} renderOrder={2}><boxGeometry args={size} /></mesh>
              <Line ref={lineRef() as never} points={edges} segments color={MOUNT_EDGE} lineWidth={1} dashed dashSize={4} gapSize={3} transparent opacity={0} />
            </group>
          );
        }
        const ax = h.normal_axis ?? 0;
        // the wall is on the side of the plate away from the frame's centre; the screw heads sit just outside it
        const wallSide = c[ax] >= 0 ? h.max_mm[ax] : h.min_mm[ax];
        const out = c[ax] >= 0 ? 1 : -1;
        const rot: [number, number, number] = ax === 0 ? [0, 0, Math.PI / 2] : ax === 2 ? [Math.PI / 2, 0, 0] : [0, 0, 0];
        return (
          <group key={h.id}>
            <mesh position={c} material={mats.plate} raycast={() => null}><boxGeometry args={size} /></mesh>
            <Line ref={lineRef() as never} points={edges} segments color={MOUNT_EDGE} lineWidth={1} transparent opacity={0} />
            {h.screws_mm.map((s, i) => {
              const p = [...s] as Vec3; p[ax] = wallSide + out * 0.9;
              return <mesh key={i} position={p} rotation={rot} material={mats.screw} raycast={() => null}><cylinderGeometry args={[2.75, 2.75, 1.8, 16]} /></mesh>;
            })}
          </group>
        );
      })}
    </group>
  );
}

/** A routed cable (route_harness): a thin tube through its corner points, bends slightly rounded. */
function Cable({ pts, material }: { pts: Vec3[]; material: THREE.Material }) {
  const geo = useMemo(() => {
    const path = new THREE.CurvePath<THREE.Vector3>();
    for (let i = 1; i < pts.length; i++) path.add(new THREE.LineCurve3(new THREE.Vector3(...pts[i - 1]), new THREE.Vector3(...pts[i])));
    return new THREE.TubeGeometry(path as unknown as THREE.Curve<THREE.Vector3>, Math.max(8, pts.length * 10), 1.3, 6, false);
  }, [pts]);
  useEffect(() => () => geo.dispose(), [geo]);
  return <mesh geometry={geo} material={material} raycast={() => null} renderOrder={3} />;
}

/** An arrow in the tour's accent from `from` to `to` (mm), growing out of its foot. */
function Arrow({ from, to, reduced }: { from: Vec3; to: Vec3; reduced: boolean }) {
  const { quat, len } = useMemo(() => {
    const d = new THREE.Vector3(to[0] - from[0], to[1] - from[1], to[2] - from[2]);
    return { len: d.length(), quat: new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), d.clone().normalize()) };
  }, [from[0], from[1], from[2], to[0], to[1], to[2]]); // eslint-disable-line react-hooks/exhaustive-deps
  // always drawn over the frame and the see-through parts, as the reference draws its thrust arrows
  const mat = useMemo(() => new THREE.MeshStandardMaterial({ color: ACCENT, roughness: 0.55, metalness: 0.05, depthTest: false, transparent: true, opacity: 0.96 }), []);
  useEffect(() => () => mat.dispose(), [mat]);
  const g = useRef<THREE.Group>(null);
  const k = useRef(reduced ? 1 : 0);
  useFrame((_, dt) => {
    k.current = reduced ? 1 : Math.min(1, k.current + dt / 0.7);
    const e = 1 - Math.pow(1 - k.current, 3);
    g.current?.scale.set(1, Math.max(0.001, e), 1);
  });
  const head = Math.min(len * 0.22, 34);
  const shaft = Math.max(1, len - head);
  const r = Math.max(3, Math.min(6.5, len * 0.028));
  return (
    <group position={from} quaternion={quat}>
      <group ref={g}>
        <mesh position={[0, shaft / 2, 0]} material={mat} raycast={() => null} renderOrder={30}><cylinderGeometry args={[r, r, shaft, 20]} /></mesh>
        <mesh position={[0, shaft + head / 2, 0]} material={mat} raycast={() => null} renderOrder={30}><coneGeometry args={[r * 2.4, head, 28]} /></mesh>
      </group>
    </group>
  );
}

/** The parts turn see-through (an outline and a fifth of their fill) while a stage about the hardware is open, so the
 * mounts and the harness channel behind them can be seen, and turn solid again when it closes; both ease. */
function GhostParts({ on, reduced, children }: { on: boolean; reduced: boolean; children: React.ReactNode }) {
  const g = useRef<THREE.Group>(null);
  const k = useRef(on ? 1 : 0);
  useFrame((_, dt) => {
    const goal = on ? 1 : 0;
    const prev = k.current;
    let next = reduced ? goal : prev + (goal - prev) * Math.min(1, dt * 5);
    if (Math.abs(next - goal) < 0.003) next = goal;
    k.current = next;
    if (next === 0 && prev === 0) return;
    const walk = (o: THREE.Object3D, keep: boolean) => {
      const own = keep || !!o.userData?.noGhost;
      visit(o, own);
      for (const c of o.children) walk(c, own);
    };
    const visit = (o: THREE.Object3D, keep: boolean) => {
      if (keep) return;
      const mats = (o as THREE.Mesh).material as THREE.Material | THREE.Material[] | undefined;
      if (!mats) return;
      for (const m of Array.isArray(mats) ? mats : [mats]) {
        if (m.colorWrite === false) continue;
        const u = m.userData as { ghost?: { opacity: number; transparent: boolean; depthWrite: boolean } };
        if (!u.ghost) u.ghost = { opacity: m.opacity, transparent: m.transparent, depthWrite: m.depthWrite };
        const tr = next > 0.001 ? true : u.ghost.transparent;
        if (m.transparent !== tr) { m.transparent = tr; m.needsUpdate = true; }
        m.opacity = u.ghost.opacity * (1 - 0.8 * next);
        m.depthWrite = next > 0.5 ? false : u.ghost.depthWrite;
      }
    };
    if (g.current) walk(g.current, false);
  });
  return <group ref={g}>{children}</group>;
}

function Frame({ env, scene }: { env: Envelope; scene: Scene }) {
  const h = env.envelope_mm.map((v) => v / 2) as Vec3;
  const outline = useMemo(() => flat(edgePairs({ min: [-h[0], -h[1], -h[2]], max: h })), [h[0], h[1], h[2]]); // eslint-disable-line react-hooks/exhaustive-deps
  const rails = useMemo(() => [[-1, -1], [1, -1], [-1, 1], [1, 1]].map(([sx, sy]) => {
    const xs = sx < 0 ? [-h[0], -h[0] + RAIL_MM] : [h[0] - RAIL_MM, h[0]];
    const ys = sy < 0 ? [-h[1], -h[1] + RAIL_MM] : [h[1] - RAIL_MM, h[1]];
    return { min: [xs[0], ys[0], -h[2]] as Vec3, max: [xs[1], ys[1], h[2]] as Vec3 };
  }), [h[0], h[1], h[2]]); // eslint-disable-line react-hooks/exhaustive-deps
  // The end frames of a CubeSat structure: a ring of four bars joining the rails near each end, with the rails' feet
  // standing past it (CDS rail standoffs), so the frame reads as a structure and not four sticks.
  const foot = Math.min(7, h[2] * 0.1);
  const rings = useMemo(() => {
    const out: { at: Vec3; size: Vec3 }[] = [];
    const t = 4;
    for (const z of [-h[2] + foot + t / 2, h[2] - foot - t / 2]) {
      for (const sy of [-1, 1]) out.push({ at: [0, sy * (h[1] - RAIL_MM / 2), z], size: [2 * h[0] - 2 * RAIL_MM, RAIL_MM, t] });
      for (const sx of [-1, 1]) out.push({ at: [sx * (h[0] - RAIL_MM / 2), 0, z], size: [RAIL_MM, 2 * h[1] - 2 * RAIL_MM, t] });
    }
    return out;
  }, [h[0], h[1], h[2]]); // eslint-disable-line react-hooks/exhaustive-deps
  // Each rail is an L-section angle (two 1.8 mm flanges on the outer faces, the inner faces a shade darker) between
  // two solid feet that stand past the end frames.
  const angles = useMemo(() => {
    const t = 1.8; const len = 2 * h[2] - 2 * foot; const out: { at: Vec3; size: Vec3; inner: number }[] = [];
    for (const [sx, sy] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) {
      out.push({ at: [sx * (h[0] - RAIL_MM / 2), sy * (h[1] - t / 2), 0], size: [RAIL_MM, t, len], inner: sy > 0 ? 3 : 2 });
      out.push({ at: [sx * (h[0] - t / 2), sy * (h[1] - RAIL_MM / 2), 0], size: [t, RAIL_MM, len], inner: sx > 0 ? 1 : 0 });
      for (const sz of [-1, 1]) out.push({ at: [sx * (h[0] - RAIL_MM / 2), sy * (h[1] - RAIL_MM / 2), sz * (h[2] - foot / 2)], size: [RAIL_MM, RAIL_MM, foot], inner: -1 });
    }
    return out;
  }, [h[0], h[1], h[2], foot]); // eslint-disable-line react-hooks/exhaustive-deps
  const frameMats = useMemo(() => {
    const m = (c: string) => new THREE.MeshStandardMaterial({ color: c, roughness: 0.95, metalness: 0 });
    return { face: m('#f4ede1'), inner: m('#d6cab4'), foot: m('#cbbda4') };
  }, []);
  const avoid = scene.space.mustAvoid;
  const railSize: Vec3 = [RAIL_MM, RAIL_MM, env.envelope_mm[2]];
  const hatch = useMemo(() => (avoid ? hatchMaterials(railSize, SPACE.mustAvoid, 7) : null), [avoid, railSize[2]]); // eslint-disable-line react-hooks/exhaustive-deps
  const room = roomMm(env);
  const roomBox: Box = { min: [-room[0] / 2, -room[1] / 2, -room[2] / 2], max: [room[0] / 2, room[1] / 2, room[2] / 2] };
  const roomEdges = useMemo(() => flat(edgePairs(roomBox)), [room[0], room[1], room[2]]); // eslint-disable-line react-hooks/exhaustive-deps
  // A custom container is a plain box: no rails, and a centre-of-mass box only when the brief gives one.
  const plainBox = !!env.container;
  const cb = env.com_box_mm ?? [0, 0, 0];
  const hasCb = !!env.com_box_mm;
  const comEdges = useMemo(() => flat(edgePairs({ min: [-cb[0], -cb[1], -cb[2]], max: [cb[0], cb[1], cb[2]] })), [cb[0], cb[1], cb[2]]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <group>
      <Line points={outline} segments color={INK} lineWidth={1.25} transparent opacity={0.55} />
      {scene.envelope === 'frame' && !plainBox && !avoid && angles.map((a, i) => (
        <mesh key={`rail${i}`} position={a.at} raycast={() => null}
          material={a.inner < 0 ? frameMats.foot : [0, 1, 2, 3, 4, 5].map((k) => (k === a.inner ? frameMats.inner : frameMats.face))}>
          <boxGeometry args={a.size} />
          <Edges color={INK} lineWidth={1} transparent opacity={a.inner < 0 ? 0.6 : 0.45} />
        </mesh>
      ))}
      {scene.envelope === 'frame' && !plainBox && avoid && rails.map((r, i) => (
        <mesh key={i} position={[(r.min[0] + r.max[0]) / 2, (r.min[1] + r.max[1]) / 2, 0]} raycast={() => null}>
          <boxGeometry args={[RAIL_MM, RAIL_MM, env.envelope_mm[2]]} />
          <meshStandardMaterial color={avoid ? '#fbeee4' : '#f7f1e7'} roughness={0.95} metalness={0} />
          <Edges color={avoid ? SPACE.mustAvoid : INK} lineWidth={1} transparent opacity={avoid ? 0.65 : 0.4} />
          {hatch && hatch.map((m, j) => <mesh key={j} scale={1.004} material={m} raycast={() => null}><boxGeometry args={[RAIL_MM, RAIL_MM, env.envelope_mm[2]]} /></mesh>)}
        </mesh>
      ))}
      {scene.envelope === 'frame' && !plainBox && rings.map((r, i) => (
        <mesh key={`ring${i}`} position={r.at} raycast={() => null}>
          <boxGeometry args={r.size} />
          <meshStandardMaterial color="#e9dfcc" roughness={0.95} metalness={0} />
          <Edges color={INK} lineWidth={1} transparent opacity={0.6} />
        </mesh>
      ))}
      {scene.space.mayUse && (
        <group>
          <mesh raycast={() => null} renderOrder={1}>
            <boxGeometry args={room} />
            <meshBasicMaterial color={SPACE.mayUse} transparent opacity={0.16} depthWrite={false} />
          </mesh>
          <Line points={roomEdges} segments color={SPACE.mayUse} lineWidth={1} dashed dashSize={2} gapSize={3} />
        </group>
      )}
      {scene.space.mustKeep && hasCb && (
        <group>
          <mesh raycast={() => null} renderOrder={2}>
            <boxGeometry args={[cb[0] * 2, cb[1] * 2, cb[2] * 2]} />
            <meshBasicMaterial color={SPACE.mustKeep} transparent opacity={0.08} depthWrite={false} />
          </mesh>
          <Line points={comEdges} segments color={SPACE.mustKeep} lineWidth={1.5} />
        </group>
      )}
    </group>
  );
}

/** A measure line with 45 degree slash terminators, drawn over the model so it is never hidden. */
function MeasureLine({ from, to, color, dashed }: { from: Vec3; to: Vec3; color: string; dashed: boolean }) {
  const slash = RIGHT.clone().add(UP).normalize().multiplyScalar(3.2);
  const a = new THREE.Vector3(...from); const b = new THREE.Vector3(...to);
  const s = (p: THREE.Vector3): Vec3[] => [p.clone().sub(slash).toArray() as Vec3, p.clone().add(slash).toArray() as Vec3];
  const same = a.distanceTo(b) < 0.05;
  return (
    <group renderOrder={20}>
      {!same && <Line points={[from, to]} color={color} lineWidth={1.25} depthTest={false} dashed={dashed} dashSize={2} gapSize={2} renderOrder={20} />}
      <Line points={[...s(a), ...s(b)]} segments color={color} lineWidth={1.25} depthTest={false} renderOrder={20} />
    </group>
  );
}

/** The centre-of-mass limit at the centre (step 1): a dashed circle in the screen plane. */
function LimitRing({ r }: { r: number }) {
  const pts = useMemo(() => Array.from({ length: 73 }, (_, i) => {
    const a = (i / 72) * Math.PI * 2;
    return RIGHT.clone().multiplyScalar(Math.cos(a) * r).add(UP.clone().multiplyScalar(Math.sin(a) * r)).toArray() as Vec3;
  }), [r]);
  return <Line points={pts} color={SPACE.mustKeep} lineWidth={1.25} dashed dashSize={3} gapSize={3} />;
}

/** Every frame: project callout anchors (with an occlusion test against the parts) and label points, and hand them to
 * the DOM overlay. A part anchor is the centre of the part's top face, where it is now. */
function Projector({ bus, reg }: { bus: React.MutableRefObject<StageBus>; reg: Registry }) {
  const camera = useThree((s) => s.camera);
  const size = useThree((s) => s.size);
  const ray = useMemo(() => new THREE.Raycaster(), []);
  const v = useMemo(() => new THREE.Vector3(), []);
  const dir = useMemo(() => new THREE.Vector3(), []);
  useFrame(() => {
    const b = bus.current;
    if (!b.onFrame) return;
    const meshes = [...reg.values()].map((r) => r.mesh);
    const proj = (p: THREE.Vector3, test: boolean, own?: THREE.Mesh): Projected => {
      v.copy(p).project(camera);
      const x = (v.x + 1) / 2 * size.width; const y = (1 - v.y) / 2 * size.height;
      let on = x >= 0 && y >= 0 && x <= size.width && y <= size.height;
      if (on && test && meshes.length) {
        camera.getWorldDirection(dir);
        const origin = p.clone().sub(dir.clone().multiplyScalar(3000));
        ray.set(origin, dir);
        const hit = ray.intersectObjects(meshes, false).find((h) => h.object !== own);
        if (hit && hit.distance < 3000 - 1.5) on = false;
      }
      return { x, y, on };
    };
    const anchors = b.anchors.map((a) => {
      if (a.kind === 'none') return { x: 0, y: 0, on: false };
      if (a.kind === 'point') return proj(new THREE.Vector3(...a.p), !a.xray);
      const r = reg.get(a.id);
      if (!r) return { x: 0, y: 0, on: false };
      const bx = r.box();
      // an x-ray part anchor is the part's centre, shown even when other parts stand in front of it
      return a.xray
        ? proj(new THREE.Vector3((bx.min[0] + bx.max[0]) / 2, (bx.min[1] + bx.max[1]) / 2, (bx.min[2] + bx.max[2]) / 2), false)
        : proj(new THREE.Vector3((bx.min[0] + bx.max[0]) / 2, (bx.min[1] + bx.max[1]) / 2, bx.max[2]), true, r.mesh);
    });
    const points = b.points.map((p) => proj(new THREE.Vector3(...p), false));
    b.onFrame(anchors, points, { w: size.width, h: size.height });
  });
  return null;
}

/** Step 8: one slow 20 degree turn over 2.4 s, then still. */
function Turntable({ on, children }: { on: boolean; children: React.ReactNode }) {
  const g = useRef<THREE.Group>(null);
  const t = useRef(0);
  useEffect(() => { t.current = 0; if (g.current) g.current.rotation.z = 0; }, [on]);
  useFrame((_, dt) => {
    if (!on || !g.current || t.current >= 1) return;
    t.current = Math.min(1, t.current + dt / 2.4);
    const k = t.current < 0.5 ? 2 * t.current * t.current : 1 - (-2 * t.current + 2) ** 2 / 2;
    g.current.rotation.z = (k * 20 * Math.PI) / 180;
  });
  return <group ref={g}>{children}</group>;
}

export default function StoryStage({ scene, env, bus, ctrlRef, resetN, reserveTop, reduced, compact, onZoom, insetLeft, onPick, pad }: Props) {
  const reg = useMemo<Registry>(() => new Map(), []);
  const hz = env.envelope_mm[2] / 2;
  const content = useMemo(() => {
    const pts: number[][] = [[-env.envelope_mm[0] / 2, -env.envelope_mm[1] / 2], [env.envelope_mm[0] / 2, env.envelope_mm[1] / 2]];
    for (const b of scene.boxes) pts.push([b.min[0], b.min[1]], [b.max[0], b.max[1]]);
    const xs = pts.map((p) => p[0]); const ys = pts.map((p) => p[1]);
    return { cx: (Math.min(...xs) + Math.max(...xs)) / 2, cy: (Math.min(...ys) + Math.max(...ys)) / 2, span: Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)) };
  }, [scene.boxes, env]);
  return (
    <Canvas orthographic camera={{ position: [1500 * ISO_DIR.x, 1500 * ISO_DIR.y, 1500 * ISO_DIR.z], up: [0, 0, 1], zoom: 1, near: -4000, far: 8000 }}
      gl={{ antialias: true, alpha: true }} dpr={[1, 2]} aria-hidden="true" style={{ touchAction: 'none' }}>
      <Rig scene={scene} env={env} resetN={resetN} compact={compact} reserveTop={reserveTop} onZoom={onZoom} insetLeft={insetLeft} pad={pad} />
      <hemisphereLight args={['#fffaf0', '#d9ccb6', 1.0]} position={[0, 0, 1]} />
      <directionalLight position={[-300, -200, 500]} intensity={1.4} color="#fff6e8" />
      <directionalLight position={[300, 300, 100]} intensity={0.35} />
      <Turntable on={scene.turn && !reduced}>
        <Frame env={env} scene={scene} />
        {scene.hardware && <HardwareLayer hw={scene.hardware} reduced={!!reduced} />}
        {(scene.arrows ?? []).map((a) => <Arrow key={a.id} from={a.from} to={a.to} reduced={!!reduced} />)}
        <GhostParts on={scene.ghost ?? !!scene.hardware?.focus} reduced={!!reduced}>
          {scene.boxes.map((b) => <PartBox key={b.id} b={b} travelS={reduced ? 0 : scene.travelS} reg={reg} onPick={onPick} reduced={reduced} />)}
        </GhostParts>
        {scene.measures.map((m) => (
          <MeasureLine key={m.id} from={m.from} to={m.to} dashed={m.tone === 'unproven'}
            color={m.tone === 'err' ? STATUS_HEX.fail : m.tone === 'unproven' ? STATUS_HEX.unproven : INK} />
        ))}
        {scene.com && <Line points={[[0, 0, 0], scene.com]} color={scene.comTone === 'err' ? STATUS_HEX.fail : scene.comTone === 'unproven' ? STATUS_HEX.unproven : INK} lineWidth={1} dashed dashSize={2} gapSize={2} depthTest={false} renderOrder={21} />}
        {scene.comLimit != null && <LimitRing r={scene.comLimit} />}
      </Turntable>
      <group position={[content.cx, content.cy, -hz - 0.4]} rotation={[Math.PI / 2, 0, 0]}>
        <ContactShadows opacity={0.28} blur={2.4} color="#5a4a35" scale={content.span * 1.6} far={hz * 2 + 20} resolution={512} />
      </group>
      <Projector bus={bus} reg={reg} />
      <OrbitControls ref={ctrlRef as never} makeDefault enableDamping={false} enablePan={false} minZoom={0.15} maxZoom={14}
        onChange={() => { const c = ctrlRef.current as unknown as { object: THREE.OrthographicCamera } | null; if (c) onZoom?.(c.object.zoom); }} />
    </Canvas>
  );
}
