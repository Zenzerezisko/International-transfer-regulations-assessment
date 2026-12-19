import { ExternalLink, LibraryBig } from 'lucide-react';
import { useAssessmentList } from '../hooks/useAssessments';
import { useQueries } from '@tanstack/react-query';
import { api } from '../services/api';
import { assessmentKeys } from '../hooks/useAssessments';
import { ErrorState, Loading, EmptyState } from '../components/ui/States';
import { PageHeading, StatusPill } from '../components/ui/Status';

export default function LegalPage() {
  const list = useAssessmentList(0, 25);
  const details = useQueries({ queries: (list.data?.items ?? []).map((item) => ({ queryKey: assessmentKeys.detail(item.assessment_id), queryFn: ({ signal }: { signal: AbortSignal }) => api.get(item.assessment_id, signal), staleTime: 60_000 })) });
  const refs = new Map<string, { provision: string; source_url: string; relevance: string; version?: string }>();
  for (const detail of details) for (const ref of detail.data?.legal_references ?? []) refs.set(`${ref.provision}-${ref.source_url}`, ref);
  return <><PageHeading eyebrow="Reference index" title="Legal framework" description="Source links returned by the assessment engine. The configured knowledge base is not exposed as a general API." />
    {list.isLoading || details.some((q) => q.isLoading) ? <Loading label="Collecting references from saved assessments" /> : list.isError ? <ErrorState message={list.error.message} retry={() => void list.refetch()} /> : refs.size === 0 ? <EmptyState title="No assessment-linked references available"><LibraryBig size={18} /> The backend does not currently provide a standalone legal reference library. Create an assessment to see references attached to its findings.</EmptyState> : <div className="reference-list">{[...refs.values()].map((ref) => <article className="panel reference-card" key={`${ref.provision}-${ref.source_url}`}><div className="reference-top"><span className="article-tag">{ref.provision}</span><StatusPill value="provided" label="Assessment source" /></div><h2>{ref.relevance}</h2>{ref.version && <p>Source version: {ref.version}</p>}<a href={ref.source_url} target="_blank" rel="noreferrer" className="button button-quiet">Open authoritative source <ExternalLink size={14} /></a></article>)}</div>}
    <p className="field-note legal-caveat">This screen displays sources returned by backend assessments. It does not provide legal advice or independently interpret legal requirements.</p>
  </>;
}
