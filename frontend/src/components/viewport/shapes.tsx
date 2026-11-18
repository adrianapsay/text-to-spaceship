// How the packer sees each part: the shapes of the collision ladder (backend collision/validate.py), drawn inside the
// part's own frame so they follow its pose, size factor and exploded offset.
//   boxes   G1 compound boxes: what the box decoder packs, certified to contain the part
//   hull    G2 convex hull: the tightest convex wrap
//   pieces  G3 convex cover: convex pieces that hug the shape, for pairs too close for hulls
//   mesh    G4 the exact triangles, the final check
// Proxies come from GET /api/parts/{id}/proxy?level=G1|G2|G3 (canonical frame, mm, the same frame as the mesh).
import * as THREE from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { useEffect, useMemo, useState } from 'react';
import type { Part } from '../../api/types';
import { hasSession, session } from '../../api/session';
import { partKey } from './geometry';

export type ShapeMode = 'solid' | 'boxes' | 'hull' | 'pieces' | 'mesh';

export const SHAPES: { id: ShapeMode; label: string; caption: string }[] = [
  { id: 'solid', label: 'Solid', caption: 'The parts as drawn.' },
  {
    id: 'boxes',
    label: 'Packing boxes',
    caption: 'The boxes the search packs with. They are quick to place and always contain the whole part. The collision check tries them first.',
  },
  {
    id: 'hull',
    label: 'Convex hull',
    caption: 'The tightest convex wrap around each part, as if shrink-wrapped. The collision check tries these when the boxes overlap.',
  },
  {
    id: 'pieces',
    label: 'Convex pieces',
    caption: 'Each part split into convex pieces that follow its shape closely, for pairs too close for hulls.',
  },
  {
    id: 'mesh',
    label: 'Mesh',
    caption: 'Every triangle of each part’s surface. The final collision check works on these exact shapes.',
  },
];

const LEVEL: Partial<Record<ShapeMode, 'G1' | 'G2' | 'G3'>> = { boxes: 'G1', hull: 'G2', pieces: 'G3' };

interface ProxyResponse {
  level: string;
  boxes?: number[][];
  hulls?: { positions: number[]; indices: number[] }[];
}

const cache = new Map<string, Promise<THREE.BufferGeometry | null>>();

function build(r: ProxyResponse): THREE.BufferGeometry | null {
  const parts: THREE.BufferGeometry[] = [];
  for (const b of r.boxes ?? []) {
    const [x0, y0, z0, x1, y1, z1] = b;
    const g = new THREE.BoxGeometry(Math.max(x1 - x0, 1e-3), Math.max(y1 - y0, 1e-3), Math.max(z1 - z0, 1e-3));
    g.translate((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2);
    g.deleteAttribute('uv');
    parts.push(g);
  }
  for (const h of r.hulls ?? []) {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(h.positions, 3));
    g.setIndex(h.indices);
    // ConvexHull's simplices are unoriented; render both sides and compute flat normals per face
    const flat = g.toNonIndexed();
    flat.computeVertexNormals();
    g.dispose();
    parts.push(flat);
  }
  if (!parts.length) return null;
  const nonIndexed = parts.map((p) => (p.index ? p.toNonIndexed() : p));
  const merged = mergeGeometries(nonIndexed, false);
  parts.forEach((p) => p.dispose());
  merged?.computeBoundingSphere();
  return merged;
}

/** The proxy shape of one part at one level (null while loading, for 'solid' and 'mesh', or when unavailable). */
export function useProxyGeometry(part: Part, mode: ShapeMode): THREE.BufferGeometry | null {
  const level = LEVEL[mode];
  const key = level ? `${partKey(part)}|${level}` : '';
  const [g, setG] = useState<THREE.BufferGeometry | null>(null);
  useEffect(() => {
    if (!level || !hasSession() || part.status === 'NEEDS_UNITS' || part.status === 'ANALYSING') {
      setG(null);
      return;
    }
    let alive = true;
    let p = cache.get(key);
    if (!p) {
      p = session()
        .api.partProxy(part.id, level)
        .then((r) => build(r as ProxyResponse))
        .catch(() => {
          cache.delete(key);
          return null;
        });
      cache.set(key, p);
    }
    p.then((geo) => alive && setG(geo));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return g;
}

/** The proxy drawn as a tinted, see-through solid with its facet edges. */
export function ProxyOverlay({ part, mode, color }: { part: Part; mode: ShapeMode; color: string }) {
  const geo = useProxyGeometry(part, mode);
  const fill = useMemo(
    () =>
      new THREE.MeshStandardMaterial({
        color,
        transparent: true,
        opacity: mode === 'boxes' ? 0.32 : 0.42,
        roughness: 0.6,
        metalness: 0,
        flatShading: true,
        side: THREE.DoubleSide,
        depthWrite: false,
      }),
    [color, mode],
  );
  const lineColor = useMemo(() => `#${new THREE.Color(color).lerp(new THREE.Color('#ffffff'), 0.45).getHexString()}`, [color]);
  const edges = useMemo(() => {
    if (!geo) return null;
    return new THREE.LineSegments(new THREE.EdgesGeometry(geo, 12), new THREE.LineBasicMaterial({ color: lineColor, transparent: true, opacity: 0.95 }));
  }, [geo, lineColor]);
  useEffect(() => () => fill.dispose(), [fill]);
  useEffect(
    () => () => {
      edges?.geometry.dispose();
      (edges?.material as THREE.Material | undefined)?.dispose();
    },
    [edges],
  );
  if (!geo) return null;
  return (
    <group userData={{ proxy: mode }}>
      <mesh geometry={geo} material={fill} renderOrder={2} raycast={() => null} />
      {edges ? <primitive object={edges} /> : null}
    </group>
  );
}

/** The exact mesh's triangles as a wireframe. */
export function MeshWire({ geometry, color }: { geometry: THREE.BufferGeometry; color: string }) {
  const obj = useMemo(() => {
    const c = `#${new THREE.Color(color).lerp(new THREE.Color('#ffffff'), 0.5).getHexString()}`;
    return new THREE.LineSegments(new THREE.WireframeGeometry(geometry), new THREE.LineBasicMaterial({ color: c, transparent: true, opacity: 0.55 }));
  }, [geometry, color]);
  useEffect(
    () => () => {
      obj.geometry.dispose();
      (obj.material as THREE.Material).dispose();
    },
    [obj],
  );
  return <primitive object={obj} />;
}
