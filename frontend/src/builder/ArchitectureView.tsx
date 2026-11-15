// V3 CubeSat Builder — Design: the answer first (does a size pass, and what would change that), then the manifest
// beside the satellite. Left, what fills the mass, power and volume, and every part grouped by subsystem with the same
// fixed furniture (its name, one number, one sentence; the rest opens on request). Right, the size switch, the 3D
// model and the readouts. The compatibility checks close the page, worst first.
import { useState } from 'react';
import type { Analysis, CatalogList, Check, CheckStatus, Pick, PickItem, SlotInfo } from './analysisTypes';
import { checkTitle, dimsText, listText, PICK_TEXT, powerText, priceText, prose, sentence, STATUS_TEXT, num, withUnit } from './analysisTypes';
import { Badge, Button, Notice, NumberField, Panel, StatusIcon } from '../components/ui';
import { DesignStrip } from './DesignStrip';
import { ManifestStacks, SizeSwitch } from './Manifest';
import { Spacecraft3D, type StlLoad } from './PreviewView';
import { SUBSYSTEMS, subsystemOf } from './subsystems';

const PICK_TONE = { recommended: 'neutral', user: 'ok', none: 'neutral', missing: 'err', placeholder: 'warn' } as const;
const CHECK_TONE: Record<CheckStatus, 'ok' | 'warn' | 'err' | 'neutral'> = { compatible: 'ok', assumptions: 'warn', incompatible: 'err', unknown: 'neutral' };
const CHECK_ORDER: CheckStatus[] = ['incompatible', 'unknown', 'assumptions', 'compatible'];

export function orbitText(o: Analysis['orbit']): string {
  const lt = o.ltdn_h;
  const hh = lt == null ? null : `${Math.floor(lt)}:${String(Math.round((lt % 1) * 60)).padStart(2, '0')}`;
  return `${num(o.alt_km)} km, ${o.sso ? 'sun-synchronous ' : ''}${num(o.inc_deg)}° inclination${hh ? `, equator southbound at ${hh} local time` : ''}`;
}

export function ChecksPanel({ checks, collapsible }: { checks: Check[]; collapsible?: boolean }) {
  const groups = CHECK_ORDER.map((s) => [s, checks.filter((c) => c.status === s)] as const).filter(([, cs]) => cs.length);
  const ok = checks.filter((c) => c.status === 'compatible').length;
  const body = (
      <div className="checks">
        {groups.map(([s, cs]) => (
          <details key={s} open={s === 'incompatible' || s === 'unknown'} data-testid={`checks-${s}`}>
            <summary>
              <Badge tone={CHECK_TONE[s]}>{STATUS_TEXT[s]}</Badge>
              <span className="muted">{cs.length}</span>
            </summary>
            <ul>
              {cs.map((c, i) => (
                <li key={`${c.rule}-${c.title}-${i}`}>
                  <strong>{checkTitle(c.title)}</strong>
                  <span>{full(prose(c.detail))}</span>
                  {c.fix ? <span className="muted">{full(prose(c.fix))}</span> : null}
                </li>
              ))}
            </ul>
          </details>
        ))}
      </div>
  );
  if (collapsible)
    return (
      <details className="panel compat" id="compat" data-testid="compat">
        <summary className="panel-head">
          <h2>Compatibility checks</h2>
          <span className="caption">
            {ok} of {checks.length} compatible
          </span>
          <span className="right muted small">Show</span>
        </summary>
        <div className="panel-body">{body}</div>
      </details>
    );
  return (
    <Panel id="compat" title="Compatibility checks" caption={`${ok} of ${checks.length} compatible`}>
      {!checks.length ? <span className="muted small">No checks yet.</span> : null}
      {body}
    </Panel>
  );
}

/** A clause as a whole sentence: a capital first letter and exactly one full stop. */
const full = (t: string) => `${sentence(t.trim()).replace(/[.\s]+$/, '')}.`;

/** "Star tracker" → "star tracker", but "GNSS receiver" stays as it is. */
const lower = (s: string) => (s.length > 1 && s[1] === s[1].toLowerCase() ? s[0].toLowerCase() + s.slice(1) : s);

const GEOMETRY_TONE = { manufacturer: 'ok', reconstructed: 'neutral', bbox: 'warn', placeholder: 'err' } as const;

/** A pick's reason without the ranking machinery ("Ranked first for …"), which opens with the part's details. */
function splitWhy(why: string): { what: string; ranked: string | null } {
  const k = why.indexOf(' Ranked first for ');
  return k < 0 ? { what: why, ranked: null } : { what: why.slice(0, k), ranked: why.slice(k + 1) };
}

/** Changing a slot: the alternatives with the reasons they were not picked, any part of the slot's kind, a quantity. */
function Picker(props: { p: Pick; slot: SlotInfo | undefined; catalog: CatalogList | null; busy: boolean; onUse: (component: string | null, qty: number) => void; onReset: () => void; onClose: () => void }) {
  const { p } = props;
  const [qty, setQty] = useState<number>(p.items[0]?.qty ?? 1);
  const [other, setOther] = useState('');
  const kinds = props.slot?.categories ?? [];
  const parts = (props.catalog?.components ?? []).filter((c) => kinds.includes(c.category));
  return (
    <div className="bq-picker stack small" style={{ gap: 6 }} data-testid={`picker-${p.slot}`}>
      {p.alternatives.length ? (
        <table className="data small">
          <tbody>
            {p.alternatives.map((alt) => (
              <tr key={alt.id}>
                <td>{alt.name}</td>
                <td className="muted">{alt.reason}</td>
                <td>
                  <Button size="small" disabled={props.busy} onClick={() => props.onUse(alt.id, qty)} aria-label={`Use ${alt.name}`} data-testid={`use-${p.slot}-${alt.id}`}>
                    Use
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <span className="muted">No other candidates were ranked for this slot.</span>
      )}
      <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
        <label className="row" style={{ gap: 4 }}>
          Any part of this kind
          <select aria-label={`Any part for ${p.label}`} value={other} onChange={(e) => setOther(e.target.value)}>
            <option value="">Choose…</option>
            {parts.map((c) => (
              <option key={c.id} value={c.id}>
                {c.manufacturer} {c.product}
              </option>
            ))}
          </select>
        </label>
        <Button size="small" disabled={props.busy || !other} onClick={() => props.onUse(other, qty)}>
          Use it
        </Button>
        <label className="row" style={{ gap: 4 }}>
          Quantity
          <NumberField value={qty} onCommit={(v) => setQty(Math.max(1, Math.round(v)))} label="Quantity" min={1} max={12} width={50} />
        </label>
        <Button size="small" disabled={props.busy} onClick={() => props.onUse(null, 1)} data-testid={`remove-${p.slot}`}>
          Leave it out
        </Button>
        {p.status === 'user' || p.recommended ? (
          <Button size="small" disabled={props.busy} onClick={props.onReset} data-testid={`reset-${p.slot}`}>
            Back to the recommendation
          </Button>
        ) : null}
        <Button size="small" onClick={props.onClose}>
          Close
        </Button>
      </div>
    </div>
  );
}

/** One manifest line: the part's fixed furniture, its details and the picker on request. */
function ManifestLine(props: {
  sid: string;
  p: Pick;
  a: Analysis;
  open: boolean;
  onToggle: () => void;
  busy: boolean;
  slot: SlotInfo | undefined;
  catalog: CatalogList | null;
  onSelect: (slot: string, component: string | null, qty: number) => void;
  onUnselect: (slot: string) => void;
}) {
  const { sid, p, a } = props;
  const [picking, setPicking] = useState(false);
  const sub = subsystemOf(sid);
  const { what, ranked } = splitWhy(p.why);
  const items = p.items;
  const mass = items.reduce<number | null>((n, it) => (it.mass_kg == null || n == null ? null : n + it.mass_kg * it.qty), 0);
  const name = items.length ? items.map((it) => `${it.name}${it.qty > 1 ? ` ×${it.qty}` : ''}`).join(', ') : PICK_TEXT[p.status];
  const detailsId = `slot-${sid}-details`;
  return (
    <li className={`mline${props.open ? ' open' : ''}${p.flags.length ? ' flagged' : ''}`} data-testid={`slot-${sid}`}>
      <button type="button" className="mline-row" aria-expanded={props.open} aria-controls={detailsId} onClick={props.onToggle}>
        <span className="dot" style={{ background: sub.css }} aria-hidden />
        <span className="mline-main">
          <span className="mline-title">
            <span className="mline-name">{name}</span>
            <span className="mline-slot">{p.label}</span>
          </span>
          <span className="mline-why">{prose(what)}</span>
        </span>
        <span className="mline-side">
          {p.flags.length ? (
            <Badge tone="warn" title={p.flags.map((f) => full(prose(f))).join(' ')}>
              {p.flags.length === 1 ? '1 caution' : `${p.flags.length} cautions`}
            </Badge>
          ) : null}
          {p.status !== 'recommended' ? <Badge tone={PICK_TONE[p.status]}>{PICK_TEXT[p.status]}</Badge> : null}
          {p.place === 'external' && items.length ? (
            <Badge tone="neutral" title="Outside the structure: counted in mass and power, shown in the preview, not packed by the optimiser">
              not packed
            </Badge>
          ) : null}
          <span className="num mline-mass">{items.length ? (mass == null ? 'mass n/p' : withUnit(mass, 'kg')) : ''}</span>
          <svg className="chev" width="14" height="14" viewBox="0 0 14 14" aria-hidden>
            <path d="M4 5.5 7 8.5l3-3" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </span>
      </button>
      {props.open ? (
        <div className="mline-details" id={detailsId}>
          {p.flags.map((f) => (
            <p key={f} className="mline-flag">
              <StatusIcon tone="warn" />
              <span>{full(prose(f))}</span>
            </p>
          ))}
          {items.map((it: PickItem) => (
            <div key={it.id} className="mline-part">
              <div className="row" style={{ gap: 8 }}>
                {it.url ? (
                  <a href={it.url} target="_blank" rel="noreferrer">
                    {it.name}
                  </a>
                ) : (
                  <strong>{it.name}</strong>
                )}
                {a.geometry?.[it.id] ? (
                  <Badge tone={GEOMETRY_TONE[a.geometry[it.id].origin]} title="Where this part's geometry comes from">
                    {a.geometry[it.id].origin_text}
                  </Badge>
                ) : null}
              </div>
              <dl className="specs">
                <div>
                  <dt>Mass</dt>
                  <dd className="num">{it.mass_kg != null ? withUnit(it.mass_kg, 'kg') : 'not published'}</dd>
                </div>
                <div>
                  <dt>Size</dt>
                  <dd className="num">{dimsText(it.dims_mm)}</dd>
                </div>
                <div>
                  <dt>Power</dt>
                  <dd>{powerText(it.power_w)}</dd>
                </div>
                <div>
                  <dt>Price</dt>
                  <dd>{priceText(it.price)}</dd>
                </div>
              </dl>
            </div>
          ))}
          {ranked ? <p className="muted small" style={{ margin: 0 }}>{prose(ranked)}</p> : null}
          {p.recommended ? (
            <p className="muted small" style={{ margin: 0 }}>
              {p.recommended.items.length ? `The recommendation was ${listText(p.recommended.items.map((i) => i.name))}.` : 'The recommendation was to leave it out.'}
            </p>
          ) : null}
          {picking ? (
            <Picker
              p={p}
              slot={props.slot}
              catalog={props.catalog}
              busy={props.busy}
              onUse={(c, q) => {
                props.onSelect(sid, c, q);
                setPicking(false);
              }}
              onReset={() => {
                props.onUnselect(sid);
                setPicking(false);
              }}
              onClose={() => setPicking(false)}
            />
          ) : (
            <div>
              <Button size="small" disabled={props.busy} onClick={() => setPicking(true)} aria-label={`Change ${p.label}`} data-testid={`change-${sid}`}>
                Change the {lower(p.label)}
              </Button>
            </div>
          )}
        </div>
      ) : null}
    </li>
  );
}

export function ArchitectureSection(props: {
  a: Analysis;
  stale: boolean;
  busy: boolean;
  catalog: CatalogList | null;
  slots: SlotInfo[];
  onSelect: (slot: string, component: string | null, qty: number) => void;
  onUnselect: (slot: string) => void;
  /** set the CubeSat size (null: the recommendation) */
  onSize?: (sizeU: number | null) => void;
  /** reopen one of the mission questions */
  onEditQuestion?: (qid: string) => void;
  onTrade?: () => void;
  onSend?: () => void;
  onChecks?: () => void;
  loadStl?: StlLoad;
}) {
  const { a, stale } = props;
  const [open, setOpen] = useState<string | null>(null);
  const [showNone, setShowNone] = useState(false);
  // the answer first: does a size pass, and if not, what would change that
  const passes = !a.failures.length;
  const passing = a.trade.find((t) => t.feasible && t.size_u !== a.size_u);
  const imagingFails = a.checks.some((c) => c.status === 'incompatible' && (c.rule === 'gsd' || c.rule === 'aperture'));
  // a design-level flag that already shows on its part's line is not repeated above the manifest
  const rowFlags = new Set(Object.values(a.picks).flatMap((p) => p.flags));
  const looseFlags = a.flags.filter((f) => !rowFlags.has(f));
  const all = a.slots.map((s) => s.id).filter((s) => a.picks[s]);
  // slots the design does not need (e.g. wheels inside an integrated attitude unit) fold into one line
  const none = all.filter((s) => a.picks[s].status === 'none' && open !== s);
  const shown = showNone || none.length < 2 ? all : all.filter((s) => !none.includes(s));
  const flagged = (sid: string) => (a.picks[sid].flags.length || a.picks[sid].status === 'missing' ? 0 : 1);
  const groups = SUBSYSTEMS.map((sub) => ({ sub, ids: shown.filter((sid) => subsystemOf(sid).id === sub.id).sort((x, y) => flagged(x) - flagged(y)) })).filter((g) => g.ids.length);
  const line = (sid: string) => (
    <ManifestLine
      key={sid}
      sid={sid}
      p={a.picks[sid]}
      a={a}
      open={open === sid}
      onToggle={() => setOpen(open === sid ? null : sid)}
      busy={props.busy}
      slot={props.slots.find((s) => s.id === sid)}
      catalog={props.catalog}
      onSelect={props.onSelect}
      onUnselect={props.onUnselect}
    />
  );
  return (
    <div className="design-view" data-testid="architecture" aria-busy={stale}>
      <header className="verdict" data-testid="arch-verdict">
        <div className="verdict-text">
          <h2>
            <span className={passes ? 'i-ok' : 'i-err'}>
              <StatusIcon tone={passes ? 'ok' : 'err'} size={18} />
            </span>
            {passes ? `This ${a.size_label} design passes every hard check.` : 'No size passes every check yet.'}
          </h2>
          <p>{passes ? prose(a.size_why) : `${a.size_label} comes closest, but ${listText(a.failures.map(prose))}.`}</p>
        </div>
        <div className="verdict-actions">
          {!passes && passing && props.onSize ? (
            <Button variant="primary" disabled={props.busy} onClick={() => props.onSize?.(passing.size_u)} data-testid="use-passing-size">
              Use {passing.label}, which passes
            </Button>
          ) : null}
          {!passes && imagingFails && props.onEditQuestion ? (
            <Button variant={passing ? 'default' : 'primary'} disabled={props.busy} onClick={() => props.onEditQuestion?.('imaging.gsd_m')} data-testid="relax-gsd">
              Change the pixel size you asked for
            </Button>
          ) : null}
          {!passes && props.onTrade ? (
            <Button onClick={props.onTrade} data-testid="to-trade">
              Compare sizes
            </Button>
          ) : null}
          {passes && props.onSend ? (
            <Button variant="primary" onClick={props.onSend} data-testid="to-send">
              Send to packing
            </Button>
          ) : null}
        </div>
      </header>
      {stale ? (
        <Notice tone="info" role="status">
          Recomputing for your latest change. This is still design version {a.design_version}.
        </Notice>
      ) : null}
      {looseFlags.map((f) => (
        <Notice key={f} tone="warn">
          {full(prose(f))}
        </Notice>
      ))}
      <div className="design-grid" style={{ opacity: stale ? 0.6 : 1 }}>
        <section className="manifest" aria-label="Manifest">
          <ManifestStacks a={a} />
          <div className="manifest-list">
            {groups.map((g) => (
              <div key={g.sub.id} className="mgroup">
                <h3>
                  <span className="dot" style={{ background: g.sub.css }} aria-hidden />
                  {g.sub.label}
                </h3>
                <ul data-testid="slots">{g.ids.map(line)}</ul>
              </div>
            ))}
            {!showNone && none.length >= 2 ? (
              <div className="mgroup none" data-testid="slots-not-needed">
                <p>
                  {sentence(listText(none.map((s, i) => (i ? lower(a.picks[s].label) : a.picks[s].label))))} aren't needed.
                  {(() => {
                    const whys = [...new Set(none.map((s) => a.picks[s].why).filter(Boolean))];
                    return whys.length === 1 ? ` ${whys[0]}` : null;
                  })()}
                </p>
                <Button size="small" variant="default" className="ghost" onClick={() => setShowNone(true)} aria-label={`Show the ${none.length} slots not needed`}>
                  Show
                </Button>
              </div>
            ) : null}
            {a.missing_hardware.length ? (
              <p className="small muted" style={{ margin: 0, maxWidth: '75ch' }} data-testid="missing-hardware">
                The design also needs {listText(a.missing_hardware)}.
              </p>
            ) : null}
          </div>
        </section>
        <section className="model" aria-label="The satellite">
          {props.onSize ? <SizeSwitch a={a} busy={props.busy} onSize={props.onSize} /> : null}
          <Spacecraft3D a={a} stale={stale} loadStl={props.loadStl} height={440} />
          <DesignStrip a={a} stale={false} compact onChecks={props.onChecks} />
          <details className="orbit-why">
            <summary>
              Orbit <span className="muted">{orbitText(a.orbit)}</span>
            </summary>
            <p>{prose(a.orbit.why)}</p>
          </details>
        </section>
      </div>
      <ChecksPanel checks={a.checks} collapsible />
    </div>
  );
}
