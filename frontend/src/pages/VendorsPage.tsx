import { Link, useParams } from 'react-router-dom';
import { ArrowUpRight, Building2 } from 'lucide-react';
import { useQueries } from '@tanstack/react-query';
import { api } from '../services/api';
import { assessmentKeys, useAssessmentList } from '../hooks/useAssessments';
import { ErrorState, Loading, EmptyState } from '../components/ui/States';
import { PageHeading, StatusPill } from '../components/ui/Status';

export default function VendorsPage() {
  const { id } = useParams();
  const query = useAssessmentList(0, 20);
  const detailQueries = useQueries({ queries: (query.data?.items ?? []).map((item) => ({ queryKey: assessmentKeys.detail(item.assessment_id), queryFn: ({ signal }: { signal: AbortSignal }) => api.get(item.assessment_id, signal), staleTime: 60_000 })) });
  const grouped = new Map<string, NonNullable<(typeof detailQueries)[number]['data']>[]>();
  for (const detail of detailQueries) if (detail.data) grouped.set(detail.data.vendor_details.name, [...(grouped.get(detail.data.vendor_details.name) ?? []), detail.data]);
  const vendorEntries = [...grouped.entries()].filter(([name]) => !id || name === id);
  return <><PageHeading eyebrow="Third-party relationships" title="Vendor intelligence" description="Read-only vendor directory grouped from saved assessment records. No separate vendor registry is available." />
    {query.isLoading || detailQueries.some((q) => q.isLoading) ? <Loading label="Loading vendor details from assessments" /> : query.isError ? <ErrorState message={query.error.message} retry={() => void query.refetch()} /> : vendorEntries.length === 0 ? <EmptyState title="No matching vendors in the assessment registry">Create an assessment to build a vendor view from saved assessment records.</EmptyState> : <><p className="field-note">Grouped by vendor name from the latest 20 saved assessment records. This is not a separate vendor registry.</p><div className="vendor-grid">{vendorEntries.map(([name, items]) => { const latest = items[0]; const subprocessors = [...new Set(items.flatMap((item) => item.vendor_details.subprocessors))]; return <article className="panel vendor-card" key={name}><div className="vendor-card-top"><div className="vendor-icon"><Building2 size={19} /></div><StatusPill value={latest.residual_risk.category} label={`${latest.residual_risk.category} residual risk`} /></div><h2>{name}</h2><p>{latest.vendor_details.country_of_establishment ?? 'Country not provided'} · {items.length} {items.length === 1 ? 'assessment' : 'assessments'}</p><div className="vendor-card-meta"><span>Legal entity</span><strong>{latest.vendor_details.legal_entity ?? 'Not provided'}</strong><span>GDPR role reported</span><strong>{latest.vendor_details.gdpr_role.replaceAll('_', ' ')}</strong><span>Subprocessors listed</span><strong>{subprocessors.length ? subprocessors.join(', ') : 'None listed in these assessments'}</strong><span>Service</span><strong>{latest.vendor_details.service_description ?? 'Not provided'}</strong><span>Transfer status</span><StatusPill value={latest.transfer_status} /><span>Latest assessment</span><Link to={`/assessments/${latest.assessment_id}`}>{latest.questionnaire.title} <ArrowUpRight size={13} /></Link></div><Link className="button button-quiet vendor-open" to={`/vendors/${encodeURIComponent(name)}`}>View assessments</Link></article>; })}</div></>}
  </>;
}
