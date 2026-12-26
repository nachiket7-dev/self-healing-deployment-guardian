/** Real releases: the shapes the online guardian sends (backend/app/online), and what they mean in words. */
import { formatMs } from "./format";
import type { GuardState, Verdict } from "./types";

export type Role = "v1" | "v2"; // the version that was serving, and the new one
export type Phase = "starting" | "deploying" | "learning" | "watching" | "recovering" | "explaining" | "ended";
export type ReleaseOutcome = "taken_back" | "good" | "never_served" | "stopped" | "needs_person";

export interface CheckSide {
  requests: number;
  errors: number;
  error_rate: number;
  p95_ms: number;
}

/** A few seconds of the same test requests to both versions. */
export interface ReleaseCheck {
  idx: number;
  serving: Role;
  visitor_got: string | null;
  /** False while the guardian is still learning what normal is. */
  judged: boolean;
  verdict: Verdict;
  state: GuardState;
  sides: Record<Role, CheckSide>;
}

export interface Entry {
  seq: number;
  who: "guardian" | "helper" | "you";
  text: string;
  at_s: number;
  kind: "note" | "started" | "switch" | "warning" | "bad" | "good" | "finding" | "question" | "answer" | "quiet";
  facts: string[];
  basis: "direct" | "indirect" | "not_sure" | "reading" | "guess" | null;
  pending: boolean;
}

export interface Fact {
  key: string;
  kind: "change" | "measured" | "log" | "check";
  title: string;
  lines: string[];
}

export interface Release {
  id: number;
  version: string;
  title: string;
  from_version: string;
  /** The version that visitors get. */
  serving: string;
  phase: Phase;
  outcome: ReleaseOutcome | null;
  started_at: string;
  windows: ReleaseCheck[];
  thread: Entry[];
  facts: Record<string, Fact>;
}

export interface Offer {
  version: string;
  title: string;
  changes: { file: string; text: string }[];
  /** What will happen, written by the guardian. */
  plan: string[];
}

export interface Room {
  /** Changes when the guardian was restarted, which means that it forgot everything. */
  boot: string;
  app: { name: string; about: string; serving: string };
  releases: Offer[];
  release: Release | null;
  watch_windows: number;
}

export const isGoing = (r: Release | null | undefined): boolean => !!r && r.phase !== "ended";
export const versionOf = (r: Release, role: Role) => (role === "v1" ? r.from_version : r.version);

export const RELEASE_OUTCOME: Record<ReleaseOutcome, string> = {
  taken_back: "Taken back, recovered",
  good: "Stayed good",
  never_served: "Never served",
  stopped: "Stopped, no result",
  needs_person: "Unresolved, needs a person",
};

/** How the release stands, in one sentence. The first thing on the page. */
export function describeRelease(r: Release, watch: number): string {
  const [old, next] = [r.from_version, r.version];
  const last = r.windows.at(-1);
  switch (r.phase) {
    case "starting":
      return `Getting both places ready for ${next}. Visitors are on ${old}.`;
    case "deploying":
      return `Render is starting ${next}. Visitors stay on ${old}.`;
    case "learning":
      return `${next} is up. First I measure what normal looks like, and visitors stay on ${old}.`;
    case "watching": {
      const done = r.windows.filter((w) => w.judged).length;
      if (last?.judged && last.state === "suspect") return `${next} had a bad check. Visitors are still on it, and I am watching closely.`;
      return `Visitors get ${next}. ${done === 0 ? "The first check is under way" : `${done} of ${watch} checks done, and all is well`}.`;
    }
    case "recovering":
      return `${next} went bad. Everyone is back on ${old}, and I am checking that it is well.`;
    case "explaining":
      return r.outcome === "needs_person" ? `${old} is not well either. This needs a person.` : `${next} was taken back, and ${old} is well again. The helper is reading what was recorded.`;
    case "ended":
      break;
  }
  switch (r.outcome) {
    case "taken_back":
      return `${next} was taken back. ${old} is serving again, and it was checked.`;
    case "good":
      return `${next} stayed good for the whole watch. ${old} is back in its place.`;
    case "never_served":
      return `${next} never reached a visitor. ${old} was serving the whole time.`;
    case "needs_person":
      return `${old} is not well either. This needs a person.`;
    default:
      return `The release stopped, so there is no result. Visitors are on ${old}.`;
  }
}

const side = (name: string, s: CheckSide) => `${s.errors} of ${s.requests} requests to ${name} failed, p95 ${formatMs(s.p95_ms).replace(" ", "\u00a0")}`;

/** One check in words, under the picture. */
export function describeCheck(r: Release, w: ReleaseCheck | undefined): string {
  if (!w) return "Test requests start once the new version is up.";
  const [now, other] = w.serving === "v1" ? (["v1", "v2"] as const) : (["v2", "v1"] as const);
  const both = [now, other].filter((role) => w.sides[role].requests > 0).map((role) => `${side(versionOf(r, role), w.sides[role])}.`);
  const measured = `Check ${w.idx}: ${both.join(" ")}`;
  if (!w.judged) return `${measured} I was still learning what normal looks like.`;
  const verdict = { breach: `That is a bad check for ${versionOf(r, now)}.`, healthy: `That is a good check for ${versionOf(r, now)}.`, no_data: "Too few answers to judge." }[w.verdict];
  return `${measured} ${verdict}`;
}

/** 84 seconds as "1:24". */
export const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
