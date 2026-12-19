export type StatusTone = 'cyan' | 'teal' | 'amber' | 'coral' | 'muted';
export function statusTone(value?: string | null): StatusTone {
  const normalized = value?.toLowerCase() ?? 'unknown';
  if (normalized.includes('indicated') && !normalized.includes('no_')) return 'cyan';
  if (normalized.includes('covered') || normalized.includes('available') || normalized === 'yes' || normalized === 'low' || normalized === 'provided') return 'teal';
  if (normalized.includes('high') || normalized.includes('critical') || normalized.includes('issue')) return 'coral';
  if (normalized.includes('unknown') || normalized.includes('indeterminate') || normalized.includes('not_identified')) return 'muted';
  return 'amber';
}
