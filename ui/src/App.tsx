import { lazy, Suspense } from 'react';
import { Route, Routes } from 'react-router-dom';
import { PageShell, Skeleton } from './components/ui';
import { PrimeBanner } from './components/PrimeBanner';
import { usePrimeWatcher } from './lib/queries';
import { BrandTheme } from './world/BrandTheme';
import { PopChat } from './world/PopChat';
import { useSmoothScroll } from './world/motion';

// Routes are code-split so each screen loads on demand.
const Atrium = lazy(() => import('./pages/Atrium'));
const Dashboard = lazy(() => import('./pages/Dashboard'));
const Scriptorium = lazy(() => import('./pages/Scriptorium'));
const Sources = lazy(() => import('./pages/Sources'));
const Brief = lazy(() => import('./pages/Brief'));
const Personas = lazy(() => import('./pages/Personas'));
const PersonaChat = lazy(() => import('./pages/PersonaChat'));
const Panel = lazy(() => import('./pages/Panel'));
const Vera = lazy(() => import('./pages/Vera'));
const Experiments = lazy(() => import('./pages/Experiments'));
const ExperimentWizard = lazy(() => import('./pages/ExperimentWizard'));
const ExperimentDetail = lazy(() => import('./pages/ExperimentDetail'));
const Studies = lazy(() => import('./pages/Studies'));
const StudyDetail = lazy(() => import('./pages/StudyDetail'));
const Deliverables = lazy(() => import('./pages/Deliverables'));
const DeliverableDetail = lazy(() => import('./pages/DeliverableDetail'));
const Pulse = lazy(() => import('./pages/Pulse'));
const Run = lazy(() => import('./pages/Run'));

function RouteFallback() {
  return (
    <PageShell bare>
      <Skeleton className="h-56 w-full" radius={30} />
      <Skeleton className="h-40 w-full" radius={22} />
    </PageShell>
  );
}

export default function App() {
  // Observe background priming app-wide so calibrated personas are surfaced the
  // moment they are ready, on any route, without opening the Personas tab.
  const primeStatus = usePrimeWatcher();
  useSmoothScroll();
  return (
    <Suspense fallback={<RouteFallback />}>
      <Routes>
        <Route path="/" element={<Atrium />} />
        <Route path="/ledger" element={<Dashboard />} />
        <Route path="/scriptorium" element={<Scriptorium />} />
        <Route path="/sources" element={<Sources />} />
        <Route path="/brief" element={<Brief />} />
        <Route path="/personas" element={<Personas />} />
        <Route path="/personas/:id" element={<PersonaChat />} />
        <Route path="/panel" element={<Panel />} />
        <Route path="/vera" element={<Vera />} />
        <Route path="/vera/experiments" element={<Experiments />} />
        <Route path="/vera/experiments/new" element={<ExperimentWizard />} />
        <Route path="/vera/experiments/:id/edit" element={<ExperimentWizard />} />
        <Route path="/vera/experiments/:id" element={<ExperimentDetail />} />
        <Route path="/studies" element={<Studies />} />
        <Route path="/studies/:id" element={<StudyDetail />} />
        <Route path="/deliverables" element={<Deliverables />} />
        <Route path="/deliverables/:id" element={<DeliverableDetail />} />
        <Route path="/pulse" element={<Pulse />} />
        <Route path="/run" element={<Run />} />
      </Routes>
      <PrimeBanner status={primeStatus} />
      <BrandTheme />
      <PopChat />
    </Suspense>
  );
}
