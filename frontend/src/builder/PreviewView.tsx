// V3 CubeSat Builder — 3D Spacecraft Preview: the CubeSat envelope with its parts in an illustrative arrangement
// (arrange.ts), external hardware on the faces and marked "not packed". Parts with imported CAD (the maker's model or a
// reconstruction) are drawn with it, turned to lie as their box does; the others as boxes of their published size. It
// shows sizes and where things go, not the optimiser's packing; parts without a published size are drawn as small
// stand-ins and listed.
import { useEffect, useMemo, useRef, useState } from 'react';
import * as THREE from 'three';
import { STLLoader } from 'three/examples/jsm/loaders/STLLoader.js';
import { Canvas } from '@react-three/fiber';
import type { Vec3 } from '../api/types';
import { CameraRig, viewportKeyHandler, type CameraApi } from '../components/viewport/Scene';
import type { Analysis } from './analysisTypes';
import { arrange, axisTurn, drawPlan, MESH_MAX_FACES, type PlacedBox } from './arrange';
import { Badge, Notice, Panel } from '../components/ui';
import { slotHex, subsystemOf } from './subsystems';

/** Fetches a part's STL (mm, centred) — the API client's builderCadStl. */
export type StlLoad = (cid: string, v?: string) => Promise<ArrayBuffer>;

// one parse per imported model: keyed by the part and its import time (a re-import is a new key)
const parsed = new Map<string, Promise<THREE.BufferGeometry>>();

function modelGeometry(load: StlLoad, cid: string, v?: string): Promise<THREE.BufferGeometry> {
  const key = `${cid}@${v ?? ''}`;
  let p = parsed.get(key);
  if (!p) {
    p = load(cid, v).then((buf) => {
      const g = new STLLoader().parse(buf);
      g.computeVertexNormals();
      return g;
    });
    p.catch(() => parsed.delete(key));
    parsed.set(key, p);
  }
  return p;
}

const OVERFLOW = '#EF4444';

/** A part as its published box in its subsystem's colour; a part that does not fit as arranged keeps its colour
 *  and gets a red outline, so the model agrees with the manifest and the misfit still reads. */
function Box({ b }: { b: PlacedBox }) {
  const edges = useMemo(() => (b.overflow ? new THREE.EdgesGeometry(new THREE.BoxGeometry(...b.size)) : null), [b.overflow, b.size]);
  return (
    <group position={b.center}>
      <mesh>
        <boxGeometry args={b.size} />
        <meshStandardMaterial color={slotHex(b.slot)} transparent opacity={b.external ? 0.55 : b.unsized ? 0.35 : b.overflow ? 0.45 : 0.92} wireframe={b.unsized} />
      </mesh>
      {edges ? (
        <>
          <lineSegments geometry={edges}>
            <lineBasicMaterial color={OVERFLOW} />
          </lineSegments>
          <lineSegments geometry={edges} scale={[1.015, 1.015, 1.015]}>
            <lineBasicMaterial color={OVERFLOW} />
          </lineSegments>
          <lineSegments geometry={edges} scale={[1.03, 1.03, 1.03]}>
            <lineBasicMaterial color={OVERFLOW} />
          </lineSegments>
        </>
      ) : null}
    </group>
  );
}

/** A part drawn with its imported model, turned so its sides lie as its box's do; the box until the model arrives. */
function Model({ b, cid, extents, v, load }: { b: PlacedBox; cid: string; extents: number[]; v?: string; load: StlLoad }) {
  const [geo, setGeo] = useState<THREE.BufferGeometry | null>(null);
  useEffect(() => {
    let live = true;
    modelGeometry(load, cid, v).then(
      (g) => live && setGeo(g),
      () => undefined,
    );
    return () => {
      live = false;
    };
  }, [load, cid, v]);
  const turn = useMemo(() => {
    const m = axisTurn(extents, b.size);
    const r = new THREE.Matrix4().set(m[0][0], m[0][1], m[0][2], 0, m[1][0], m[1][1], m[1][2], 0, m[2][0], m[2][1], m[2][2], 0, 0, 0, 0, 1);
    return new THREE.Quaternion().setFromRotationMatrix(r);
  }, [extents, b.size]);
  if (!geo) return <Box b={b} />;
  return (
    // dispose={null}: the geometry is shared by every copy of the part and kept for the next render
    <mesh geometry={geo} position={b.center} quaternion={turn} dispose={null}>
      <meshStandardMaterial color={b.overflow ? OVERFLOW : slotHex(b.slot)} transparent={b.external} opacity={b.external ? 0.8 : 1} />
    </mesh>
  );
}

function Envelope({ outer }: { outer: [number, number, number] }) {
  const edges = useMemo(() => new THREE.EdgesGeometry(new THREE.BoxGeometry(...outer)), [outer]);
  return (
    <lineSegments geometry={edges}>
      <lineBasicMaterial color="#8794AB" />
    </lineSegments>
  );
}

/** The design's satellite on the ink stage: the envelope, the parts as their published boxes or imported CAD,
 *  coloured by subsystem. An illustrative arrangement (arrange.ts), not the optimiser's packing. */
export function Spacecraft3D(props: { a: Analysis; stale?: boolean; loadStl?: StlLoad; height?: number | string; hint?: boolean }) {
  const { a, loadStl } = props;
  const { outer, boxes } = useMemo(() => arrange(a), [a]);
  const plan = useMemo(() => drawPlan(boxes, a.geometry), [boxes, a.geometry]);
  const cam = useRef<CameraApi>(null);
  const span = useMemo(() => {
    const ext = boxes.reduce((m, b) => Math.max(m, ...b.center.map((c, i) => Math.abs(c) + b.size[i] / 2)), 0);
    const r = Math.max(ext, ...outer.map((v) => v / 2)) * 1.45;
    return [r, r, r] as Vec3;
  }, [boxes, outer]);
  return (
    <div
      className="viewport-wrap stage"
      style={{ height: props.height ?? 460, flex: 'none', opacity: props.stale ? 0.55 : 1 }}
      tabIndex={0}
      role="region"
      aria-label={`3D view of the ${a.size_label} design`}
      onKeyDown={viewportKeyHandler(() => cam.current, {})}
      data-testid="spacecraft-3d"
    >
      <Canvas frameloop="demand" dpr={[1, 2]} camera={{ position: [420, -520, 300], up: [0, 0, 1], fov: 35, near: 0.1, far: 50000 }}>
        <ambientLight intensity={0.75} />
        <directionalLight position={[300, -420, 520]} intensity={1.35} />
        <directionalLight position={[-320, 260, -240]} intensity={0.5} />
        <CameraRig ref={cam} size={span} fitKey={a.size_u} />
        <Envelope outer={outer} />
        {plan.map(({ box: b, cid, model }) =>
          model && loadStl ? <Model key={b.id} b={b} cid={cid} extents={model.extents_mm} v={model.imported} load={loadStl} /> : <Box key={b.id} b={b} />,
        )}
      </Canvas>
      <div className="vp-overlay tl">
        <span className="vp-chip">{a.size_label}</span>
        {boxes.some((b) => b.overflow) ? (
          <>
            {' '}
            <span className="vp-chip err">Parts outlined in red don't fit this quick arrangement. Pack and verify places them properly.</span>
          </>
        ) : null}
      </div>
      {props.hint !== false ? (
        <div className="vp-overlay br">
          <span className="vp-chip">Drag to turn · F to fit · 1–6 views</span>
        </div>
      ) : null}
    </div>
  );
}

export function PreviewSection(props: { a: Analysis; stale: boolean; loadStl?: StlLoad }) {
  const { a, loadStl } = props;
  const { boxes } = useMemo(() => arrange(a), [a]);
  const plan = useMemo(() => drawPlan(boxes, a.geometry), [boxes, a.geometry]);
  const withModel = new Set(plan.filter((p) => p.model && loadStl).map((p) => p.box.name));
  const heavy = [...new Set(plan.filter((p) => p.heavy).map((p) => p.box.name))];
  const unsized = boxes.filter((b) => b.unsized);
  const over = boxes.filter((b) => b.overflow);
  const seen = new Set<string>();
  const legend = boxes.filter((b) => {
    const k = `${b.slot}:${b.name}`;
    if (seen.has(k)) return false;
    seen.add(k);
    return true;
  });
  return (
    <div className="grid-2" data-testid="preview" aria-busy={props.stale}>
      <Panel title={`3D preview, ${a.size_label}`} caption="An illustrative arrangement of sizes and places, not the optimiser's packing.">
        <Spacecraft3D a={a} stale={props.stale} loadStl={loadStl} />
      </Panel>
      <Panel title="In the preview">
        {props.stale ? <Notice tone="info">Recomputing. This is still design version {a.design_version}.</Notice> : null}
        {over.length ? <Notice tone="err">{over.map((b) => b.name).join(', ')} {over.length > 1 ? "don't" : "doesn't"} fit this quick arrangement. The packer in Pack and verify searches for a layout that does.</Notice> : null}
        {unsized.length ? <Notice tone="warn">These have no published size and are drawn as 20 mm stand-ins: {[...new Set(unsized.map((b) => b.name))].join(', ')}.</Notice> : null}
        {heavy.length ? (
          <Notice tone="info">
            Imported CAD over {MESH_MAX_FACES.toLocaleString('en-US')} triangles is drawn as boxes: {heavy.join(', ')}.
          </Notice>
        ) : null}
        <ul className="legend-list" data-testid="preview-legend">
          {legend.map((b) => (
            <li key={`${b.slot}:${b.name}`}>
              <span className="dot" aria-hidden style={{ background: subsystemOf(b.slot).css }} />
              <span>{b.name}</span>
              <span className="muted small">{subsystemOf(b.slot).label}</span>
              {withModel.has(b.name) ? <Badge tone="ok">imported CAD</Badge> : null}
              {b.external ? <Badge tone="neutral">not packed</Badge> : null}
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
}
