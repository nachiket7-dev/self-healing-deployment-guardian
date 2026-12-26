import { Link, Route, Routes } from "react-router-dom";

import { AppShell } from "./components/layout/AppShell";
import { PageHeader } from "./components/ui/PageHeader";
import { DesignSystemPage } from "./pages/DesignSystemPage";
import { EvaluationPage } from "./pages/EvaluationPage";
import { IncidentsPage } from "./pages/IncidentsPage";
import { ReleasePage } from "./pages/ReleasePage";
import { RunDetailPage } from "./pages/RunDetailPage";
import { ScenariosPage } from "./pages/ScenariosPage";
import { TuningPage } from "./pages/TuningPage";

const NotFound = () => (
  <>
    <PageHeader title="Page not found" description="That address doesn't match a page here." />
    <Link to="/">Go to scenarios</Link>
  </>
);

export function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<ScenariosPage />} />
        <Route path="release" element={<ReleasePage />} />
        <Route path="runs/:id" element={<RunDetailPage />} />
        <Route path="incidents" element={<IncidentsPage />} />
        <Route path="evaluation" element={<EvaluationPage />} />
        <Route path="tuning" element={<TuningPage />} />
        {import.meta.env.DEV && <Route path="design" element={<DesignSystemPage />} />}
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
