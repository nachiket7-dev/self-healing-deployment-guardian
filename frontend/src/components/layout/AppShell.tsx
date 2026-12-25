import { NavLink, Outlet } from "react-router-dom";

import { cn } from "@/lib/cn";
import { SandboxBanner } from "../domain/SandboxBanner";

const NAV = [
  { to: "/", label: "Scenarios", end: true },
  { to: "/incidents", label: "Incidents" },
  { to: "/evaluation", label: "Evaluation" },
  { to: "/tuning", label: "Tuning" },
];

export function AppShell() {
  const nav = import.meta.env.DEV ? [...NAV, { to: "/design", label: "Design system" }] : NAV;
  return (
    <>
      <header className="sticky top-0 z-(--z-sticky-nav) border-b border-rule bg-paper">
        <div className="container flex h-14 items-center gap-6 max-sm:h-auto max-sm:flex-wrap max-sm:gap-y-1 max-sm:pt-3 max-sm:pb-1">
          <NavLink to="/" aria-label="Deployment Guardian, home" className="font-display text-title font-medium text-ink no-underline">
            Deployment Guardian
          </NavLink>
          <nav aria-label="Main" className="-mx-2 flex min-w-0 flex-1 gap-1 overflow-x-auto max-sm:basis-full">
            {nav.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  cn(
                    "inline-flex h-9 items-center rounded-pill px-3 text-sm font-medium whitespace-nowrap no-underline transition-colors duration-(--dur-micro) pointer-coarse:h-11",
                    isActive ? "bg-paper-3 text-ink" : "text-ink-2 hover:bg-paper-3 hover:text-ink",
                  )
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>
        </div>
      </header>
      <SandboxBanner />
      <main className="container py-8">
        <Outlet />
      </main>
    </>
  );
}
