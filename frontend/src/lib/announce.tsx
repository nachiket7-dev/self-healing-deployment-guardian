import { useEffect, useState } from "react";

let say: (text: string) => void = () => {};

/** Tell a screen reader what just happened, for changes that only show as pixels. Keep it to one or two sentences. */
export const announce = (text: string) => say(text);

/** The one place announcements appear. It is on the page from the start, because one that is added later is often not read. */
export function Announcer() {
  const [last, setLast] = useState({ text: "", count: 0 });
  useEffect(() => {
    say = (text) => setLast((l) => ({ text, count: l.count + 1 }));
    return () => void (say = () => {});
  }, []);
  return (
    <div role="status" data-announcer className="visually-hidden">
      <p key={last.count}>{last.text}</p>
    </div>
  );
}

/**
 * For a button that disappears when it is pressed, such as "Try again": hand the focus to the region it was in,
 * so the next Tab goes on from there and not from the top of the page.
 */
export function handOver(from: HTMLElement) {
  const home = from.closest<HTMLElement>("[data-results]") ?? from.closest<HTMLElement>("main");
  if (!home) return;
  home.tabIndex = -1;
  home.focus({ preventScroll: true });
}
