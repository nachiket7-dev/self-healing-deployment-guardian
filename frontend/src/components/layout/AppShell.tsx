import { useEffect, useRef, type ReactNode } from "react";
import { NavLink, Outlet, useLocation, useNavigationType } from "react-router-dom";

import { Announcer } from "@/lib/announce";
import { cn } from "@/lib/cn";
import { SandboxBanner } from "../domain/SandboxBanner";

/** On a phone all five must fit in one row, so the first one is shortened there. Its name stays whole. */
const NAV: { to: string; label: ReactNode; end?: boolean }[] = [
  { to: "/release", label: <span>Release<span className="max-sm:sr-only"> room</span></span> },
  { to: "/", label: "Scenarios", end: true },
  { to: "/incidents", label: "Incidents" },
  { to: "/evaluation", label: "Evaluation" },
  { to: "/tuning", label: "Tuning" },
];

export function AppShell() {
  const nav = import.meta.env.DEV ? [...NAV, { to: "/design", label: "Design system" }] : NAV;
  const main = useRef<HTMLElement>(null);
  const { pathname } = useLocation();
  const how = useNavigationType();
  const shown = useRef(pathname);
  // A new page starts at its top with the focus on it. Without this both stay where the old page left them.
  useEffect(() => {
    if (shown.current === pathname) return;
    shown.current = pathname;
    if (how !== "POP") window.scrollTo(0, 0); // going back keeps the place you left
    main.current?.focus({ preventScroll: true });
  }, [pathname, how]);
  return (
    <>
      <a
        href="#content"
        onClick={(e) => {
          e.preventDefault(); // the address keeps the page's settings, not a jump mark
          main.current?.focus();
        }}
        className="fixed top-2 left-2 z-(--z-tooltip) rounded-pill bg-paper-2 px-3 py-2 text-sm font-medium text-ink not-focus:sr-only"
      >
        Skip to the content
      </a>
      <header className="sticky top-0 z-(--z-sticky-nav) border-b border-rule bg-paper">
        <div className="container flex h-14 items-center gap-6 max-sm:h-auto max-sm:flex-wrap max-sm:gap-y-1 max-sm:pt-3 max-sm:pb-1">
          <NavLink to="/" aria-label="Deployment Guardian, home" className="font-display text-title font-medium text-ink no-underline">
            Deployment Guardian
          </NavLink>
          <nav
            aria-label="Main"
            onFocus={(e) => e.target.scrollIntoView({ block: "nearest", inline: "nearest" })} // a browser leaves a link that is half in view as it is
            className="-mx-2 flex min-w-0 flex-1 gap-1 overflow-x-auto max-sm:basis-full max-sm:gap-0"
          >
            {nav.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  cn(
                    "inline-flex h-9 items-center rounded-pill px-3 text-sm max-sm:px-1.5 font-medium whitespace-nowrap no-underline transition-colors duration-(--dur-micro) focus-visible:-outline-offset-2 pointer-coarse:h-11",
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
      <main ref={main} id="content" tabIndex={-1} aria-labelledby="page-title" className="container py-8 outline-none">
        <Outlet />
      </main>
      <Announcer />
    </>
  );
}
