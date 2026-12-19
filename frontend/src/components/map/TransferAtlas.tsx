import { useEffect, useMemo, useRef } from 'react';
import { geoEqualEarth, geoGraticule10, geoInterpolate, geoPath } from 'd3-geo';
import { select } from 'd3-selection';
import { zoom, zoomIdentity } from 'd3-zoom';
import { feature } from 'topojson-client';
import type { Topology } from 'topojson-specification';
import topology from 'world-atlas/countries-110m.json';
import { Globe2, RotateCcw, ZoomIn, ZoomOut } from 'lucide-react';
import { useQueries } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { api } from '../../services/api';
import { assessmentKeys, useAssessmentList } from '../../hooks/useAssessments';
import { countryPosition } from '../../utils/geo';
import type { AssessmentResult } from '../../types/models';

const width = 900; const height = 440;

export function TransferAtlas({ large = false }: { large?: boolean }) {
  const svgRef = useRef<SVGSVGElement>(null);
  const navigate = useNavigate();
  const list = useAssessmentList(0, 20);
  const detailQueries = useQueries({ queries: (list.data?.items ?? []).map((item) => ({ queryKey: assessmentKeys.detail(item.assessment_id), queryFn: ({ signal }: { signal: AbortSignal }) => api.get(item.assessment_id, signal), staleTime: 60_000 })) });
  const typedTopology = topology as unknown as Topology;
  const countries = useMemo(() => feature(typedTopology, typedTopology.objects.countries as never) as unknown as { features: Array<{ type: string; geometry: unknown }> }, []);
  const projection = useMemo(() => geoEqualEarth().fitExtent([[12, 14], [width - 12, height - 14]], { type: 'Sphere' } as never), []);
  const path = useMemo(() => geoPath(projection), [projection]);
  const routeData = detailQueries.flatMap((query) => query.data ? [query.data] : []);
  const supported = routeData.map((item) => ({ item, from: countryPosition(item.questionnaire.exporter_country), to: countryPosition(item.transfer_analysis.destination_country) })).filter((route): route is { item: AssessmentResult; from: [number, number]; to: [number, number] } => Boolean(route.from && route.to));

  const zoomRef = useRef(zoom<SVGSVGElement, unknown>());
  useEffect(() => {
    const node = svgRef.current; if (!node) return;
    const svg = select(node); const layer = svg.select<SVGGElement>('.zoom-layer');
    const behavior = zoomRef.current.scaleExtent([1, 6]).on('zoom', (event) => layer.attr('transform', event.transform.toString()));
    svg.call(behavior);
    return () => { svg.on('.zoom', null); };
  }, []);
  const zoomBy = (amount: number) => { if (!svgRef.current) return; zoomRef.current.scaleBy(select(svgRef.current), amount); };
  const reset = () => { if (!svgRef.current) return; zoomRef.current.transform(select(svgRef.current), zoomIdentity); };

  return <div className={`atlas-wrap ${large ? 'atlas-large' : ''}`}>
    <div className="atlas-toolbar"><span><i className="live-dot" /> ASSESSMENT-DRIVEN ROUTES</span><div><button className="icon-button" onClick={() => zoomBy(1.35)} aria-label="Zoom in"><ZoomIn size={15} /></button><button className="icon-button" onClick={() => zoomBy(0.74)} aria-label="Zoom out"><ZoomOut size={15} /></button><button className="icon-button" onClick={reset} aria-label="Reset map"><RotateCcw size={14} /></button></div></div>
    <svg ref={svgRef} className="atlas-svg" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="World map with assessment transfer routes" tabIndex={0} onKeyDown={(event) => { if (event.target !== event.currentTarget || !svgRef.current) return; if (event.key === '+' || event.key === '=') zoomBy(1.25); else if (event.key === '-') zoomBy(0.8); else if (event.key === 'ArrowLeft') zoomRef.current.translateBy(select(svgRef.current), 24, 0); else if (event.key === 'ArrowRight') zoomRef.current.translateBy(select(svgRef.current), -24, 0); else if (event.key === 'ArrowUp') zoomRef.current.translateBy(select(svgRef.current), 0, 24); else if (event.key === 'ArrowDown') zoomRef.current.translateBy(select(svgRef.current), 0, -24); }}><defs><radialGradient id="ocean"><stop stopColor="#10263b" /><stop offset="1" stopColor="#091625" /></radialGradient><filter id="route-glow"><feGaussianBlur stdDeviation="3" result="blur" /><feMerge><feMergeNode in="blur" /><feMergeNode in="SourceGraphic" /></feMerge></filter></defs><rect width={width} height={height} fill="url(#ocean)" /><g className="zoom-layer"><path className="atlas-graticule" d={path(geoGraticule10()) ?? ''} />{countries.features.map((country, index) => <path key={index} className="country-shape" d={path(country as never) ?? ''} />)}
      {supported.map(({ item, from, to }) => { const interpolate = geoInterpolate(from, to); const points = Array.from({ length: 41 }, (_, i) => projection(interpolate(i / 40))).filter(Boolean) as [number, number][]; const d = points.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`).join(' '); const tone = item.transfer_status === 'transfer_indicated' ? 'route-cyan' : item.transfer_status === 'indeterminate' ? 'route-amber' : 'route-muted'; const start = projection(from); const end = projection(to); return <g key={item.assessment_id} className="route-group" data-cursor="route" role="button" tabIndex={0} aria-label={`Open ${item.vendor_details.name} assessment route`} onClick={() => navigate(`/assessments/${item.assessment_id}`)} onKeyDown={(event) => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); navigate(`/assessments/${item.assessment_id}`); } }}><path d={d} className={`route-arc ${tone}`} /><circle cx={start?.[0]} cy={start?.[1]} r="4" className={`route-marker ${tone}`} /><circle cx={end?.[0]} cy={end?.[1]} r="4" className={`route-marker ${tone}`} /><title>{item.vendor_details.name}: {item.questionnaire.exporter_country} to {item.transfer_analysis.destination_country}; {item.transfer_status.replaceAll('_', ' ')}</title></g>; })}</g></svg>
    {!supported.length && <div className="atlas-empty"><Globe2 size={26} /><strong>{list.isLoading || detailQueries.some((q) => q.isLoading) ? 'Loading assessment routes' : 'Global geographic context'}</strong><span>Route lines require country names that match the bundled geographic lookup. Legal country status is not inferred.</span></div>}
    <div className="atlas-caption"><span><i className="legend-dot dot-cyan" /> Transfer indicated</span><span><i className="legend-dot dot-amber" /> Indeterminate</span><span>{supported.length} mapped of {routeData.length} loaded assessments</span></div>
  </div>;
}
