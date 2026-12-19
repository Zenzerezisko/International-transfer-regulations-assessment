import { useState } from 'react';
import { CheckCircle2, RefreshCw, SlidersHorizontal } from 'lucide-react';
import { api } from '../services/api';
import { PageHeading } from '../components/ui/Status';

export default function SettingsPage() {
  const [status, setStatus] = useState<'idle'|'checking'|'ok'|'failed'>('idle');
  const [reduced, setReduced] = useState(false);
  const check = async () => { setStatus('checking'); try { await api.list(0, 1); setStatus('ok'); } catch { setStatus('failed'); } };
  const toggleMotion = (value: boolean) => { setReduced(value); document.documentElement.dataset.motion = value ? 'reduced' : 'system'; };
  return <><PageHeading eyebrow="Workspace configuration" title="Settings" description="Connection and local interface preferences." /><section className="panel settings-panel"><div className="settings-row"><div><h2>Assessment API</h2><p>Base URL is configured through the VITE_API_BASE_URL environment setting.</p><code>{api.baseUrl}</code></div><button className="button button-quiet" onClick={() => void check()} disabled={status === 'checking'}><RefreshCw size={15} className={status === 'checking' ? 'spin' : ''} /> Check connection</button></div>{status !== 'idle' && <p className={`connection-status connection-${status}`}>{status === 'ok' ? <><CheckCircle2 size={15} /> Assessment API responded successfully.</> : status === 'failed' ? 'API connection failed. Check the URL and backend status.' : 'Checking API…'}</p>}<div className="settings-row"><div><h2>Reduced motion</h2><p>Reduce non-essential transitions and animated map effects.</p></div><label className="switch"><input type="checkbox" checked={reduced} onChange={(event) => toggleMotion(event.target.checked)} /><span /><b>{reduced ? 'On' : 'Off'}</b></label></div><div className="settings-row"><div><h2>Workspace and user</h2><p>Identity and workspace management are not available from the backend.</p></div><span className="placeholder-label"><SlidersHorizontal size={14} /> Placeholder</span></div><div className="settings-row"><div><h2>Demonstration data</h2><p>Demo data is not included. All displayed assessment information comes from the API.</p></div><span className="placeholder-label">Off</span></div></section></>;
}
