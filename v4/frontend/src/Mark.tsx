import type { Verdict } from './types';
import { statusLook, type StatusLook } from './model';

export const StatusIcon = ({ icon, size = 14 }: { icon: StatusLook['icon']; size?: number }) => {
  const p = { width: size, height: size, viewBox: '0 0 16 16', fill: 'none', stroke: 'currentColor', strokeWidth: 1.7, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const, 'aria-hidden': true };
  if (icon === 'seal') return (<svg {...p}><path d="M8 1.5l5.5 2v4.2c0 3.2-2.3 5.5-5.5 6.8C4.8 13.2 2.5 10.9 2.5 7.7V3.5z" /><path d="M5.6 8l1.7 1.7 3.2-3.4" /></svg>);
  if (icon === 'triangle') return (<svg {...p}><path d="M8 2l6.2 11H1.8z" /><path d="M8 6.6v3" /><path d="M8 11.8v.1" /></svg>);
  if (icon === 'cross') return (<svg {...p}><circle cx="8" cy="8" r="6" /><path d="M5.6 5.6l4.8 4.8M10.4 5.6l-4.8 4.8" /></svg>);
  return (<svg {...p}><circle cx="8" cy="8" r="6" strokeDasharray="2.4 2.4" /><path d="M8 5v3.4l2 1.2" /></svg>);
};

// The one certified mark. Pill, icon and word together; amber dashed for "N of M", never rounded up.
export function Mark({ verdict, passed = 0, total = 0, compact = false }: { verdict: Verdict; passed?: number; total?: number; compact?: boolean }) {
  const s = statusLook(verdict, passed, total);
  const word = compact && verdict === 'not_certified' ? `${passed} of ${total}` : s.word;
  return (
    <span className={`mark mark-${verdict}`} role="img" aria-label={s.full} title={s.full} data-verdict={verdict}>
      <StatusIcon icon={s.icon} />
      <span aria-hidden="true">{word}</span>
      {verdict === 'not_certified' && !compact && <span className="mark-count" aria-hidden="true">{passed} of {total} checks pass</span>}
    </span>
  );
}
