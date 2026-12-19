import { lazy, Suspense } from 'react';
import { useAssessmentList } from '../hooks/useAssessments';
import { ErrorState, Loading, EmptyState } from '../components/ui/States';
import { PageHeading, SectionTitle, StatusPill } from '../components/ui/Status';
import { pretty } from '../utils/display';
const RiskDistributionChart = lazy(() => import('../components/charts/RiskDistributionChart'));

export default function RiskPage() {
  const query = useAssessmentList(0, 100); const items = query.data?.items ?? [];
  const counts = ['low', 'medium', 'high', 'critical'].map((category) => ({ category: pretty(category), count: items.filter((item) => item.risk_categories.residual === category).length }));
  return <><PageHeading eyebrow="Risk intelligence" title="Risk analysis" description="Aggregations of the backend's risk categories. Scores are not transfer-permissibility findings." />
    {query.isLoading ? <Loading /> : query.isError ? <ErrorState message={query.error.message} retry={() => void query.refetch()} /> : !items.length ? <EmptyState title="Risk insights need assessments">Risk scoring is configured in the backend; the frontend only groups values returned by it.</EmptyState> : <>
      <div className="metrics-grid risk-metrics">{counts.map((x) => <div className="metric-panel" key={x.category}><div className="metric-top"><span>{x.category} residual risk</span><StatusPill value={x.category.toLowerCase()} /></div><strong>{x.count}</strong><small>Assessments in fetched records</small></div>)}</div>
      <section className="panel chart-panel"><SectionTitle kicker="RESIDUAL RISK" title="Category distribution" /><Suspense fallback={<div className="chart-wrap state-panel">Loading chart…</div>}><RiskDistributionChart data={counts} /></Suspense><p className="chart-caption">Each assessment is counted by the residual-risk category returned by the API. No risk score is recalculated in the browser.</p></section>
      <section className="panel table-panel"><div className="panel-heading"><div><span className="section-kicker">ASSESSMENT CONTRIBUTIONS</span><h2>Returned risk category by destination</h2></div></div><div className="table-scroll"><table><thead><tr><th>Vendor</th><th>Destination</th><th>Inherent</th><th>Residual</th><th>Assessment uncertainty</th></tr></thead><tbody>{items.map((item) => <tr key={item.assessment_id}><td>{item.vendor_name}</td><td>{item.vendor_country ?? 'Not provided'}</td><td><StatusPill value={item.risk_categories.inherent} /></td><td><StatusPill value={item.risk_categories.residual} /></td><td><StatusPill value={item.risk_categories.assessment_uncertainty} /></td></tr>)}</tbody></table></div></section>
      <section className="panel lower-panel"><SectionTitle kicker="DATA AVAILABILITY" title="Additional breakdowns" /><p className="field-note">Risk by transfer mechanism, GDPR article, and evidence completion is unavailable from the paginated assessment response. The frontend does not reconstruct these risk dimensions from incomplete summary fields.</p></section>
    </>}
  </>;
}
