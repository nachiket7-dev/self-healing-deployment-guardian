import { useEffect, useRef } from "react";
import { Link, Outlet, useLocation, useNavigationType } from "react-router-dom";

import { Announcer } from "@/lib/announce";
import { cn } from "@/lib/cn";
import { SandboxBanner } from "../domain/SandboxBanner";

/** The test bench: the same guardian on simulated traffic. Its pages keep the addresses they had before there was a Lab. */
const LAB = [
  { to: "/lab", label: "Scenarios" },
  { to: "/incidents", label: "Incidents" },
  { to: "/evaluation", label: "Evaluation" },
  { to: "/tuning", label: "Tuning" },
];

interface NavProps {
  label: string;
  items: { to: string; label: string; open: boolean }[];
  here: string;
  className?: string;
}

function Nav({ label, items, here, className }: NavProps) {
  return (
    <nav
      aria-label={label}
      onFocus={(e) => e.target.scrollIntoView({ block: "nearest", inline: "nearest" })} // a browser leaves a link that is half in view as it is
      className={cn("-mx-3 flex min-w-0 gap-1 overflow-x-auto max-sm:gap-0", className)}
    >
      {items.map((item) => (
        <Link
          key={item.to}
          to={item.to}
          aria-current={item.to === here ? "page" : item.open ? "true" : undefined}
          className={cn(
            "inline-flex h-9 items-center rounded-pill px-3 text-sm font-medium whitespace-nowrap no-underline transition-colors duration-(--dur-micro) focus-visible:-outline-offset-2 pointer-coarse:h-11",
            item.open ? "bg-paper-3 text-ink" : "text-ink-2 hover:bg-paper-3 hover:text-ink",
          )}
        >
          {item.label}
        </Link>
      ))}
    </nav>
  );
}

export function AppShell() {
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

  const lab = LAB.map((page) => ({ ...page, open: pathname === page.to || (page.to === "/lab" && pathname.startsWith("/runs/")) }));
  const inLab = lab.some((page) => page.open);
  const places = [
    { to: "/", label: "Release room", open: pathname === "/" },
    { to: "/lab", label: "Lab", open: inLab },
    ...(import.meta.env.DEV ? [{ to: "/design", label: "Design system", open: pathname === "/design" }] : []),
  ];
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
          <Link to="/" aria-label="Deployment Guardian, home" className="font-display text-title font-medium text-ink no-underline">
            Deployment Guardian
          </Link>
          <Nav label="Main" items={places} here={pathname} className="flex-1 max-sm:basis-full" />
        </div>
      </header>
      {inLab && (
        <div className="border-b border-rule">
          <div className="container py-1.5"><Nav label="Lab" items={lab} here={pathname} /></div>
        </div>
      )}
      <SandboxBanner />
      <main ref={main} id="content" tabIndex={-1} aria-labelledby="page-title" className="container py-8 outline-none">
        <Outlet />
      </main>
      <Announcer />
    </>
  );
}
