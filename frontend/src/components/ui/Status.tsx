import { CheckCircle2, CircleHelp, Clock3, CircleAlert } from 'lucide-react';
import clsx from 'clsx';
import { statusTone } from '../../utils/status';

export function StatusPill({ value, label }: { value?: string | null; label?: string }) {
  const tone = statusTone(value);
  const Icon = tone === 'teal' ? CheckCircle2 : tone === 'coral' ? CircleAlert : tone === 'muted' ? CircleHelp : Clock3;
  return <span className={clsx('status-pill', `tone-${tone}`)}><Icon size={13} aria-hidden="true" />{label ?? (value ? value.replaceAll('_', ' ') : 'Not provided')}</span>;
}

export function PageHeading({ eyebrow, title, description, action }: { eyebrow: string; title: string; description?: string; action?: React.ReactNode }) {
  return <div className="page-heading"><div><div className="eyebrow">{eyebrow}</div><h1>{title}</h1>{description && <p>{description}</p>}</div>{action && <div className="heading-action">{action}</div>}</div>;
}

export function SectionTitle({ kicker, title, trailing }: { kicker?: string; title: string; trailing?: React.ReactNode }) { return <div className="section-title"> <div>{kicker && <span className="section-kicker">{kicker}</span>}<h2>{title}</h2></div>{trailing}</div>; }
