import { USE_MOCKS } from "@/lib/api";

/** Always visible. The guardian only ever touches a sandbox demo service, and the UI says so. */
export function SandboxBanner() {
  return (
    <aside aria-label="About this demo" className="border-b border-rule bg-paper-3 text-sm text-ink-2">
      <div className="container py-1.5">
        Sandbox demo service. Nothing here touches a real system, and results show the control logic works, not that it is production-ready.
        {USE_MOCKS && " Mock mode: stored sample runs, no backend running."}
      </div>
    </aside>
  );
}
