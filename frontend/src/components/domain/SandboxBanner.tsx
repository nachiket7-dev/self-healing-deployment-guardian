import { useLocation } from "react-router-dom";

import { USE_MOCKS } from "@/lib/api";

/** Always visible, and always true for the page it is on: the release room really deploys, the other pages never do. */
export function SandboxBanner() {
  const real = useLocation().pathname === "/release";
  return (
    <aside aria-label="About this demo" className="border-b border-rule bg-paper-3 text-sm text-ink-2">
      <div className="container py-1.5">
        {real
          ? "Real releases of a small demo shop, on two free servers of its own. The requests are test requests, not customers."
          : `Sandbox demo service. Nothing here touches a real system, and results show the control logic works, not that it is production-ready.${USE_MOCKS ? " Mock mode: stored sample runs, no backend running." : ""}`}
      </div>
    </aside>
  );
}
