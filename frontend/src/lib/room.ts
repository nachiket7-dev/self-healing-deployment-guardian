/**
 * Talks to the online guardian. It is another server than the one behind `api.ts`: it runs on a free service that falls
 * asleep, so "no answer yet" is an ordinary state here and not an error.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { ApiError, USE_MOCKS, errorDetail } from "./api";
import { isGoing, type Release, type Reply, type Room } from "./release";

const ADDRESS: string = import.meta.env.VITE_GUARDIAN_URL ?? "";
/** Without a guardian to talk to, mock mode plays recorded releases as if there were one. */
export const PLAYBACK = USE_MOCKS && !ADDRESS;
/** Where visitors find the shop. The development server passes /guardian on, see vite.config.ts. */
const BASE = ADDRESS || "/guardian";
export const SHOP = PLAYBACK ? null : `${BASE}/shop/`;

/** A guardian that has not answered after this long is not just waking up. */
export const WAKE_LIMIT_MS = 120_000;
/** An open page looks out for a release that someone else starts, but not for ever: the guardian must be able to sleep. */
export const QUIET_LIMIT_MS = 600_000;
const pace = PLAYBACK ? { going: 200, waking: 300, quiet: false as const } : { going: 1500, waking: 3000, quiet: 15_000 };

/** Nobody is there right now: asleep, waking up, or no connection. Render answers 502 or 503 while a service wakes, and
 *  so does the guardian until it has read its past releases. */
export const isAway = (e: unknown) => e instanceof ApiError && [0, 502, 503, 504].includes(e.status);

const PATIENCE_MS = 20_000;
/** The helper has 30 seconds, and says so if it did not manage. */
const ANSWER_MS = 45_000;

async function call<T>(method: "GET" | "POST", path: string, body?: unknown, key?: string, patience = PATIENCE_MS): Promise<T> {
  if (PLAYBACK) return (await import("./playback")).play<T>(method, path, body, key);
  let res: Response;
  try {
    res = await fetch(`${BASE}/api${path}`, {
      method,
      headers: { ...(body ? { "Content-Type": "application/json" } : {}), ...(key ? { "X-Guardian-Key": key } : {}) },
      body: body ? JSON.stringify(body) : undefined,
      signal: AbortSignal.timeout(patience),
    });
  } catch {
    throw new ApiError(0, "The guardian does not answer. Its free server may have used up its hours for this month. The recordings are of real releases too.");
  }
  if (res.ok) return res.json() as Promise<T>;
  const detail = await res.json().then((j) => errorDetail(j.detail), () => `The guardian answered with an error (${res.status}).`);
  throw new ApiError(res.status, detail);
}

const isBusy = (room: Room | undefined) => Boolean(room && (isGoing(room.release) || room.release?.thread.some((e) => e.pending)));

/** The room, read often while something is going on, now and then for a while after, and then no more until asked. */
export function useRoom(enabled: boolean) {
  const qc = useQueryClient();
  const since = useRef<number | null>(null); // when the guardian was last heard, or first called
  const quietFrom = useRef<number | null>(null); // when the page was opened, or something was last going on
  const query = useQuery({
    queryKey: ["room"],
    queryFn: async () => {
      since.current ??= Date.now();
      const room = await call<Room>("GET", "/room");
      // A new page is online at once, and the guardian only after somebody has updated it by hand.
      if (!room.limits) throw new ApiError(501, "The guardian is still older than this page and cannot work with it. Try again later.");
      since.current = Date.now();
      const before = qc.getQueryData<Room>(["room"])?.release;
      if (before && before.id !== room.release?.id) void qc.invalidateQueries({ queryKey: ["release", before.id] }); // what was suggested after it is answered now, or has expired
      if (quietFrom.current === null || isBusy(room)) quietFrom.current = since.current;
      if (room.release && !isBusy(room)) qc.setQueryData(["release", room.release.id], room.release); // it stays open when the next one starts
      return room;
    },
    enabled,
    staleTime: Infinity,
    refetchInterval: (q) => {
      if (q.state.status === "error") return isAway(q.state.error) && Date.now() - (since.current ?? 0) < WAKE_LIMIT_MS ? pace.waking : false;
      if (isBusy(q.state.data)) return pace.going;
      return Date.now() - (quietFrom.current ?? 0) < QUIET_LIMIT_MS ? pace.quiet : false;
    },
  });
  const away = query.isError && isAway(query.error) && Date.now() - (since.current ?? 0) < WAKE_LIMIT_MS;
  const again = () => {
    since.current = Date.now();
    quietFrom.current = null;
    void query.refetch();
  };
  return { query, away, again, lost: useLost(query.data) };
}

/**
 * The release that was going when the guardian was restarted. It has no result, and the page must say so. A guardian
 * with a database remembers it and says so itself.
 */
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

const TICKETS = "guardian-tickets";
/** Whoever starts a release gets a ticket for it, and may answer for it. It stays in this tab, also after a reload. */
const tickets: Record<string, string> = readTickets();

function readTickets() {
  try {
    return JSON.parse(sessionStorage.getItem(TICKETS) ?? "{}") as Record<string, string>;
  } catch {
    return {}; // storage is switched off, so it lasts until a reload
  }
}

function keepTicket(id: number, ticket: string) {
  tickets[id] = ticket;
  try {
    sessionStorage.setItem(TICKETS, JSON.stringify(tickets));
  } catch {
    // the same
  }
}

/** Whether this visitor started it. */
export const isMine = (r: Pick<Release, "id">) => r.id in tickets;

export function useStartRelease() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ version, key }: { version: string; key: string }) => call<Release & { ticket: string }>("POST", "/releases", { version }, key),
    onSuccess: ({ ticket, ...release }) => {
      keepTicket(release.id, ticket);
      qc.setQueryData<Room>(["room"], (room) => room && { ...room, release });
    },
    onError: () => qc.invalidateQueries({ queryKey: ["room"] }), // it fell asleep, or somebody else was quicker: show that
  });
}

/** The answer to "keep it, or not?". It is refused if something has changed since the question was asked. */
export function useDecide() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, question, keep }: { id: number; question: number; keep: boolean }) => call<Release>("POST", `/releases/${id}/decision`, { question, keep, ticket: tickets[id] }),
    onSuccess: (release) => qc.setQueryData<Room>(["room"], (room) => room && { ...room, release }),
    onError: () => qc.invalidateQueries({ queryKey: ["room"] }),
  });
}

/**
 * A yes or no to what was suggested after a release. A yes starts the next one, which comes back with a ticket of its
 * own. It is refused if another release has begun since, or if the guardian was restarted.
 */
export function useAnswer() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, suggestion, accept, key }: { id: number; suggestion: number; accept: boolean; key: string }) =>
      call<Release & { ticket?: string }>("POST", `/releases/${id}/suggestion`, { suggestion, accept, ticket: tickets[id] }, key),
    onSuccess: ({ ticket, ...release }, { id }) => {
      if (ticket) keepTicket(release.id, ticket);
      void qc.invalidateQueries({ queryKey: ["release", id] }); // it now says what the answer was
      qc.setQueryData<Room>(["room"], (room) => room && { ...room, release });
    },
    onError: () => qc.invalidateQueries({ queryKey: ["room"] }),
  });
}

/** One release from the past. It does not change any more, except that its suggestion is answered. */
export const usePast = (id: number, enabled: boolean) => useQuery({ queryKey: ["release", id], queryFn: () => call<Release>("GET", `/releases/${id}`), enabled, staleTime: Infinity });

/** The answer comes back to this visitor only, and is not kept anywhere else. */
export const useAsk = () =>
  useMutation({ mutationFn: ({ id, text, key }: { id: number; text: string; key: string }) => call<Reply>("POST", `/releases/${id}/questions`, { text }, key, ANSWER_MS) });
