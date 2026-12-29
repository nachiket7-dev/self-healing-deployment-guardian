import { useEffect, useRef } from "react";

import { announce } from "./announce";
import { describeRelease, type Release } from "./release";

/**
 * Says aloud what a person sees happen: how a release stands when it is opened, and then each thing that was said about
 * it. Whoever pressed a button is not told that they did.
 */
export function useSpoken(r: Release, watch: number, { mine = false, aloud = true } = {}) {
  const seen = useRef<{ id?: number; done: Set<number> }>({ done: new Set() });
  useEffect(() => {
    const said = r.thread.filter((e) => !e.pending);
    const fresh = said.filter((e) => !(mine && e.who === "you") && !seen.current.done.has(e.seq));
    const opened = seen.current.id !== r.id;
    seen.current = { id: r.id, done: new Set(said.map((e) => e.seq)) }; // a recording can also go back
    if (!aloud) return;
    if (opened) announce(`Release ${r.version}, ${r.title.toLowerCase()}. ${describeRelease(r, watch, mine)}`);
    else if (fresh.length > 0) announce(fresh.map((e) => (e.who === "you" ? `A person: ${e.text}` : e.text)).join(" "));
  }, [r, watch, mine, aloud]);
}
