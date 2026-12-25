import { Link, Route, Routes } from "react-router-dom";

import { AppShell } from "./components/layout/AppShell";
import { EmptyState } from "./components/ui/DataState";
import { DesignSystemPage } from "./pages/DesignSystemPage";
import { EvaluationPage } from "./pages/EvaluationPage";
import { IncidentsPage } from "./pages/IncidentsPage";
import { RunDetailPage } from "./pages/RunDetailPage";
import { ScenariosPage } from "./pages/ScenariosPage";
import { TuningPage } from "./pages/TuningPage";

export function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<ScenariosPage />} />
        <Route path="runs/:id" element={<RunDetailPage />} />
        <Route path="incidents" element={<IncidentsPage />} />
        <Route path="evaluation" element={<EvaluationPage />} />
        <Route path="tuning" element={<TuningPage />} />
        {import.meta.env.DEV && <Route path="design" element={<DesignSystemPage />} />}
        <Route path="*" element={<EmptyState title="Page not found" body="That address doesn't match a page here." action={<Link to="/">Go to scenarios</Link>} />} />
      </Route>
    </Routes>
  );
}
