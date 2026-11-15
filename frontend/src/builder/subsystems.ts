// The manifest palette: every Builder slot belongs to one subsystem, and each subsystem owns one colour (tokens.css
// --c-*), used on the manifest stacks, the parts list and the 3D model alike, always beside the subsystem's name.

export interface Subsystem {
  id: string;
  label: string;
  /** for CSS (follows the theme) */
  css: string;
  /** for the 3D model on the ink stage */
  hex: string;
}

export const SUBSYSTEMS: Subsystem[] = [
  { id: 'payload', label: 'Payload', css: 'var(--c-payload)', hex: '#E0458A' },
  { id: 'attitude', label: 'Attitude and navigation', css: 'var(--c-attitude)', hex: '#22A06B' },
  { id: 'comms', label: 'Communications', css: 'var(--c-comms)', hex: '#0EA5C6' },
  { id: 'computer', label: 'Computer', css: 'var(--c-computer)', hex: '#8B5CF6' },
  { id: 'power', label: 'Power', css: 'var(--c-power)', hex: '#F5B700' },
  { id: 'propulsion', label: 'Propulsion', css: 'var(--c-propulsion)', hex: '#F97316' },
  { id: 'structure', label: 'Structure', css: 'var(--c-structure)', hex: '#94A3B8' },
];

const SLOT_SUBSYSTEM: Record<string, string> = {
  payload: 'payload',
  adcs: 'attitude',
  wheels: 'attitude',
  magnetorquer: 'attitude',
  star_tracker: 'attitude',
  sun_sensor: 'attitude',
  gnss: 'attitude',
  radio_ttc: 'comms',
  antenna_ttc: 'comms',
  radio_data: 'comms',
  antenna_data: 'comms',
  obc: 'computer',
  eps: 'power',
  battery: 'power',
  solar: 'power',
  propulsion: 'propulsion',
  structure: 'structure',
};

const BY_ID = new Map(SUBSYSTEMS.map((s) => [s.id, s]));
const OTHER: Subsystem = { id: 'other', label: 'Other', css: 'var(--c-unknown)', hex: '#CBD5E1' };

export function subsystemOf(slot: string): Subsystem {
  return BY_ID.get(SLOT_SUBSYSTEM[slot] ?? '') ?? OTHER;
}

/** Colour for a part in the 3D model; parts that do not fit as arranged are drawn in the collision red. */
export function slotHex(slot: string): string {
  return subsystemOf(slot).hex;
}
