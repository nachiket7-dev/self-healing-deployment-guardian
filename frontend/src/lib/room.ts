/**
 * Talks to the online guardian. It is another server than the one behind `api.ts`: it runs on a free service that falls
 * asleep, so "no answer yet" is an ordinary state here and not an error.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { ApiError, USE_MOCKS, errorDetail } from "./api";
import { isGoing, type Release, type Room } from "./release";

const ADDRESS: string = import.meta.env.VITE_GUARDIAN_URL ?? "";
/** Without a guardian to talk to, mock mode plays back recorded releases. */
export const PLAYBACK = USE_MOCKS && !ADDRESS;
/** Where visitors find the shop. The development server passes /guardian on, see vite.config.ts. */
const BASE = ADDRESS || "/guardian";
export const SHOP = PLAYBACK ? null : `${BASE}/shop/`;

/** A guardian that has not answered after this long is not just waking up. */
export const WAKE_LIMIT_MS = 120_000;
const pace = PLAYBACK ? { going: 200, waking: 300 } : { going: 1500, waking: 3000 };

/** Nobody is there right now: asleep, waking up, or no connection. Render answers 502 or 503 while a service wakes. */
export const isAway = (e: unknown) => e instanceof ApiError && [0, 502, 503, 504].includes(e.status);

async function call<T>(method: "GET" | "POST", path: string, body?: unknown, key?: string): Promise<T> {
  if (PLAYBACK) return (await import("./playback")).play<T>(method, path, body, key);
  let res: Response;
  try {
    res = await fetch(`${BASE}/api${path}`, {
      method,
      headers: { ...(body ? { "Content-Type": "application/json" } : {}), ...(key ? { "X-Guardian-Key": key } : {}) },
      body: body ? JSON.stringify(body) : undefined,
      signal: AbortSignal.timeout(20_000),
    });
  } catch {
    throw new ApiError(0, "The guardian does not answer.");
  }
  if (res.ok) return res.json() as Promise<T>;
  const detail = await res.json().then((j) => errorDetail(j.detail), () => `The guardian answered with an error (${res.status}).`);
  throw new ApiError(res.status, detail);
}

/** The room, read again and again while something is going on. When nothing is, it is left alone so that it can sleep. */
export function useRoom(enabled: boolean) {
  const since = useRef<number | null>(null); // when the guardian was last heard, or first called
  const query = useQuery({
    queryKey: ["room"],
    queryFn: async () => {
      since.current ??= Date.now();
      const room = await call<Room>("GET", "/room");
      since.current = Date.now();
      return room;
    },
    enabled,
    staleTime: Infinity,
    refetchInterval: (q) => {
      if (q.state.status === "error") return isAway(q.state.error) && Date.now() - (since.current ?? 0) < WAKE_LIMIT_MS ? pace.waking : false;
      const r = q.state.data?.release;
      return isGoing(r) || r?.thread.some((e) => e.pending) ? pace.going : false;
    },
  });
  const away = query.isError && isAway(query.error) && Date.now() - (since.current ?? 0) < WAKE_LIMIT_MS;
  const again = () => {
    since.current = Date.now();
    void query.refetch();
  };
  return { query, away, again, lost: useLost(query.data) };
}

/** The release that was going when the guardian was restarted. It has no result, and the page must say so. */
function useLost(room: Room | undefined): Release | null {
  const before = useRef<Room>(undefined);
  const [lost, setLost] = useState<Release | null>(null);
  useEffect(() => {
    if (!room) return;
    if (before.current && before.current.boot !== room.boot && isGoing(before.current.release)) setLost(before.current.release);
    if (room.release) setLost(null);
    before.current = room;
  }, [room]);
  return lost;
}

export function useStartRelease() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ version, key }: { version: string; key: string }) => call<Release>("POST", "/releases", { version }, key),
    onSuccess: (release) => qc.setQueryData<Room>(["room"], (room) => room && { ...room, release }),
    onError: (e) => void (isAway(e) && qc.invalidateQueries({ queryKey: ["room"] })), // it fell asleep: show that, and wait for it
  });
}

export function useAsk() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, text, key }: { id: number; text: string; key: string }) => call<{ asked: boolean }>("POST", `/releases/${id}/questions`, { text }, key),
    onSettled: () => qc.invalidateQueries({ queryKey: ["room"] }),
  });
}
