import { Suspense, lazy } from "react";
import { Link, Navigate, Route, Routes, useLocation } from "react-router-dom";

import { AppShell } from "./components/layout/AppShell";
import { PageHeader } from "./components/ui/PageHeader";
import { EvaluationPage } from "./pages/EvaluationPage";
import { IncidentsPage } from "./pages/IncidentsPage";
import { ReleasePage } from "./pages/ReleasePage";
import { RunDetailPage } from "./pages/RunDetailPage";
import { ScenariosPage } from "./pages/ScenariosPage";
import { TuningPage } from "./pages/TuningPage";

/** For development only. It is loaded by itself, or the samples it shows would be part of the public site. */
const DesignSystemPage = import.meta.env.DEV ? lazy(async () => ({ default: (await import("./pages/DesignSystemPage")).DesignSystemPage })) : null;

const NotFound = () => (
  <>
    <PageHeader title="Page not found" description="That address doesn't match a page here." />
    <Link to="/">Go to the release room</Link>
  </>
);

/** The release room had an address of its own before it became the first page. */
const Moved = () => <Navigate to={{ pathname: "/", search: useLocation().search }} replace />;

export function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<ReleasePage />} />
        <Route path="release" element={<Moved />} />
        <Route path="lab" element={<ScenariosPage />} />
        <Route path="runs/:id" element={<RunDetailPage />} />
        <Route path="incidents" element={<IncidentsPage />} />
        <Route path="evaluation" element={<EvaluationPage />} />
        <Route path="tuning" element={<TuningPage />} />
        {DesignSystemPage && <Route path="design" element={<Suspense><DesignSystemPage /></Suspense>} />}
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
