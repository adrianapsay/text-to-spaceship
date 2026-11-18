import type { BomRow, RunPart, VariantRecord } from './types';
import { kg, massSourceText, sourceChip, subColor, subLabel, variantName } from './model';

const roleShort = (r: string) => (r === 'packed' ? 'Packed' : r === 'external' ? 'External, not packed' : 'Frame, not packed');

export function Bom({ v, rows, parts, lit, onLight, peers }: {
  v: VariantRecord; rows: BomRow[]; parts: RunPart[]; lit: string | null; onLight: (catalogId: string) => void;
  /** The run's layouts, so the name says which try of how many. */
  peers?: { packer: string; seed?: number | null; variant_id?: string }[];
}) {
  const known = rows.filter((r) => r.line_mass_kg != null);
  const total = known.reduce((s, r) => s + (r.line_mass_kg ?? 0), 0);
  const csv = () => {
    const head = 'part_id,name,qty,mass_kg_each,line_mass_kg,vendor,source_url,role,mass_source';
    const q = (s: string | number | null | undefined) => `"${String(s ?? '').replace(/"/g, '""')}"`;
    const body = rows.map((r) => [r.part_id, r.name, r.qty, r.mass_kg, r.line_mass_kg, r.vendor, r.source_url, r.role, r.mass_source].map(q).join(','));
    const url = URL.createObjectURL(new Blob([[head, ...body].join('\n')], { type: 'text/csv' }));
    const a = document.createElement('a');
    a.href = url; a.download = `bom-${v.variant_id}.csv`; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  return (
    <section className="bom" id="bom" aria-labelledby="bom-h" tabIndex={-1} data-certified={v.certified}>
      <div className="bom-head">
        <div>
          <h2 id="bom-h">Bill of materials</h2>
          <p className="muted">
            For the {variantName(v, peers)}. {v.certified ? 'This layout is certified.' : 'This layout is not certified, so treat this list as a draft.'}{' '}
            {rows.some((r) => r.mass_source === 'user') ? 'Masses are catalog values, each with its source, except your own STL parts, which carry the mass you gave.' : 'Masses are catalog values, each with its source.'}{' '}
            Select a row to light its parts on the stage.
          </p>
        </div>
        <button className="btn" onClick={csv}>Download as CSV</button>
      </div>
      <table>
        <thead><tr><th>Part</th><th className="num">Qty</th><th className="num">Mass each</th><th className="num">Line mass</th><th>Vendor</th><th>Role</th><th>Mass source</th><th>Datasheet</th></tr></thead>
        <tbody>
          {rows.map((r) => {
            const p = parts.find((x) => x.catalog_id === r.part_id);
            const on = lit === r.part_id;
            const placed = r.role === 'packed';
            const from = p ? sourceChip(p) : null;
            return (
              <tr key={r.part_id} className={on ? 'lit' : ''}>
                <td data-label="Part">
                  <span className="dot" style={{ background: subColor(p?.subsystem) }} aria-hidden="true" />
                  {placed
                    ? <button className="linkish" aria-pressed={on} onClick={() => onLight(r.part_id)} aria-label={`${r.name}, light ${r.qty > 1 ? `its ${r.qty} units` : 'it'} on the stage`}>{r.name}</button>
                    : <span>{r.name}</span>}
                  <span className="muted small"> {p ? subLabel(p.subsystem) : ''}</span>
                  {from && <span className="chip chip-from" title={from.tip}>{from.word}</span>}
                </td>
                <td className="num" data-label="Qty">{r.qty}</td>
                <td className="num" data-label="Mass each">{kg(r.mass_kg)}</td>
                <td className="num" data-label="Line mass">{kg(r.line_mass_kg)}</td>
                <td data-label="Vendor">{r.vendor}</td>
                <td data-label="Role">{roleShort(r.role)}</td>
                <td data-label="Mass source">{massSourceText(r.mass_source)}</td>
                <td data-label="Datasheet">{r.source_url
                  ? <a href={r.source_url} target="_blank" rel="noopener noreferrer">Source<span className="sr"> for {r.name}, opens in a new tab</span></a>
                  : <span className="muted">Not published</span>}</td>
              </tr>
            );
          })}
        </tbody>
        <tfoot><tr><td data-label="Total">Total{known.length < rows.length ? ', published masses only' : ''}</td><td /><td /><td className="num" data-label="Line mass">{total.toFixed(3)} kg</td><td colSpan={4} /></tr></tfoot>
      </table>
    </section>
  );
}
