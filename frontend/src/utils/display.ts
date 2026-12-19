export function formatDate(value?: string | null) {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? '—' : new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(date);
}
export function pretty(value?: string | null) { return value ? value.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase()) : 'Not provided'; }
export function riskTone(value?: string) { return value === 'critical' || value === 'high' ? 'coral' : value === 'medium' ? 'amber' : value === 'low' ? 'teal' : 'muted'; }
