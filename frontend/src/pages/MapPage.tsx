import { Link } from 'react-router-dom';
import { useQueries } from '@tanstack/react-query';
import { PageHeading, StatusPill } from '../components/ui/Status';
import { TransferAtlas } from '../components/map/TransferAtlas';
import { assessmentKeys, useAssessmentList } from '../hooks/useAssessments';
import { api } from '../services/api';
import { EmptyState, ErrorState, Loading } from '../components/ui/States';

export default function MapPage() {
  const query = useAssessmentList(0, 100);
  const details = useQueries({ queries: (query.data?.items.slice(0, 20) ?? []).map((item) => ({ queryKey: assessmentKeys.detail(item.assessment_id), queryFn: ({ signal }: { signal: AbortSignal }) => api.get(item.assessment_id, signal), staleTime: 60_000 })) });
  return <><PageHeading eyebrow="Global flow observatory" title="Transfer landscape" description="Geographic context and assessment records. Country legal classifications are not exposed by the API." />
    {query.isLoading ? <Loading /> : query.isError ? <ErrorState message={query.error.message} retry={() => void query.refetch()} /> : <>
      <div className="panel map-page-panel"><TransferAtlas large /></div>
      <div className="map-legend"><span><i className="legend-dot dot-cyan" /> Transfer indicated by backend</span><span><i className="legend-dot dot-amber" /> Indeterminate</span><span><i className="legend-dot dot-muted" /> Geographic context only</span><span className="data-source-note">Map geometry is bundled geographic data. No country legal classification is inferred.</span></div>
      {!query.data?.items.length && <EmptyState title="No transfer routes to display">Saved assessments will appear in the route register after their details are loaded.</EmptyState>}
      <section className="panel route-register"><div className="panel-heading"><div><span className="section-kicker">ASSESSMENT DATA · LATEST 20</span><h2>Route register</h2></div></div>{details.some((item) => item.isLoading) ? <Loading label="Loading route details" /> : details.length ? <div className="route-rows">{details.flatMap((result) => result.data ? [result.data] : []).map((item) => <Link className="route-row" to={`/assessments/${item.assessment_id}`} key={item.assessment_id}><span>{item.questionnaire.exporter_country} → {item.transfer_analysis.destination_country ?? 'Destination unavailable'}</span><span className="route-line"><i /></span><strong>{item.vendor_details.name}</strong><StatusPill value={item.transfer_status} /></Link>)}</div> : <EmptyState title="No assessment relationships" />}</section>
    </>}</>;
}
