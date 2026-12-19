import { lazy, Suspense } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { AppShell } from './components/layout/AppShell';
import { Loading } from './components/ui/States';

const OverviewPage = lazy(() => import('./pages/OverviewPage'));
const NewAssessmentPage = lazy(() => import('./pages/NewAssessmentPage'));
const AssessmentsPage = lazy(() => import('./pages/AssessmentsPage'));
const ResultsPage = lazy(() => import('./pages/ResultsPage'));
const MapPage = lazy(() => import('./pages/MapPage'));
const VendorsPage = lazy(() => import('./pages/VendorsPage'));
const RiskPage = lazy(() => import('./pages/RiskPage'));
const LegalPage = lazy(() => import('./pages/LegalPage'));
const SettingsPage = lazy(() => import('./pages/SettingsPage'));

export default function App() {
  return <AppShell><Suspense fallback={<Loading label="Loading workspace" />}><Routes>
    <Route path="/" element={<OverviewPage />} />
    <Route path="/assessments/new" element={<NewAssessmentPage />} />
    <Route path="/assessments" element={<AssessmentsPage />} />
    <Route path="/assessments/:id" element={<ResultsPage />} />
    <Route path="/map" element={<MapPage />} />
    <Route path="/vendors" element={<VendorsPage />} />
    <Route path="/vendors/:id" element={<VendorsPage />} />
    <Route path="/risk" element={<RiskPage />} />
    <Route path="/legal" element={<LegalPage />} />
    <Route path="/settings" element={<SettingsPage />} />
    <Route path="*" element={<Navigate to="/" replace />} />
  </Routes></Suspense></AppShell>;
}
