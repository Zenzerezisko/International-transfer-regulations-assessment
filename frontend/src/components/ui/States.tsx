import { AlertCircle, LoaderCircle } from 'lucide-react';

export function Loading({ label = 'Loading data' }: { label?: string }) { return <div className="state-panel" role="status"><LoaderCircle className="spin" size={22} /><span>{label}</span></div>; }
export function EmptyState({ title, children }: { title: string; children?: React.ReactNode }) { return <div className="empty-state"><div className="empty-icon"><AlertCircle size={19} /></div><strong>{title}</strong>{children && <p>{children}</p>}</div>; }
export function ErrorState({ message, retry }: { message: string; retry?: () => void }) { return <div className="error-state" role="alert"><AlertCircle size={19} /><div><strong>Unable to load this data</strong><p>{message}</p>{retry && <button className="text-button" onClick={retry}>Try again</button>}</div></div>; }
