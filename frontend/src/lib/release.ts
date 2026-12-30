/** Real releases: the shapes the online guardian sends (backend/app/online), and what they mean in words. */
import { formatMs } from "./format";
import type { GuardState, Verdict } from "./types";

export type Role = "v1" | "v2"; // the version that was serving, and the new one
export type Phase = "starting" | "deploying" | "learning" | "watching" | "deciding" | "recovering" | "explaining" | "ended";
/** "good" stayed good but was not kept, so the old version is back. */
export type ReleaseOutcome = "taken_back" | "kept" | "good" | "never_served" | "stopped" | "interrupted" | "needs_person";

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
  /** Single addresses of the serving version that went wrong, over their last requests. The average can hide them. */
  trouble: { route: string; requests: number; errors: number; p95_ms: number }[];
}

export interface Entry {
  seq: number;
  who: "guardian" | "helper" | "you";
  text: string;
  at_s: number;
  kind: "note" | "started" | "switch" | "warning" | "bad" | "good" | "ask" | "decided" | "finding" | "suggestion" | "question" | "answer" | "quiet";
  facts: string[];
  basis: "direct" | "indirect" | "not_sure" | "reading" | "guess" | null;
  pending: boolean;
}

/** An answer for the one who asked. Nobody else gets to see it. */
export type Reply = Pick<Entry, "who" | "text" | "kind" | "facts"> & {
  /** What somebody could change in the code, one entry for each file. An older guardian does not send it. */
  edits?: Fact[];
};

export interface Fact {
  key: string;
  /** "code" is code that did not change, and "edit" is a change that the helper suggests. */
  kind: "change" | "code" | "measured" | "log" | "check" | "edit";
  title: string;
  lines: string[];
}

/** A next step that the person who started a release can say yes or no to, once. */
export interface Suggestion {
  id: number;
  who: "guardian" | "helper";
  /** What was suggested. The person may do the other. */
  advice: "release" | "stay";
  /** What a yes does: "release 1.2 again without the change in book_page.py". */
  step: string;
  /** The one version that a yes releases. */
  version: string;
  why: string;
  /** What will happen after a yes, written by the guardian. */
  plan: string[];
  /** Expired: another release was started, or the guardian was restarted. */
  answer: "yes" | "no" | "expired" | null;
  /** The release that a yes started. */
  led_to: number | null;
}

/** One step of a release, and who decided on it. An AI is never one of them. */
export interface Decided {
  at_s: number;
  who: "guardian" | "visitor" | "owner";
  what: string;
  why: string;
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
  /** "Keep it, or not?", while the guardian waits for a person. */
  question: { id: number; left_s: number; answered: boolean } | null;
  started_at: string;
  windows: ReleaseCheck[];
  thread: Entry[];
  facts: Record<string, Fact>;
  // An older guardian did not send or save what follows.
  /** The release that this one is without one of its changes. */
  without?: { version: string; file: string } | null;
  /** The release whose suggestion led to this one. */
  after?: { id: number; version: string; outcome: ReleaseOutcome } | null;
  suggestion?: Suggestion | null;
  decided?: Decided[];
  /** What is to blame: the key of a change, "none" or "not sure". */
  blamed?: string | null;
}

/** One moment of a recorded release. It names how many checks and decisions and which facts there were by then. */
export interface Frame extends Pick<Release, "phase" | "outcome" | "serving" | "question" | "suggestion" | "thread"> {
  at_s: number;
  windows: number;
  decided?: number;
  facts: string[];
}

export interface Offer {
  version: string;
  title: string;
  changes: { file: string; text: string }[];
  /** What will happen, written by the guardian. */
  plan: string[];
}

export type PastRelease = Pick<Release, "id" | "version" | "title" | "from_version" | "outcome" | "started_at">;

export interface History {
  /** Without a database they are forgotten at every restart. */
  lasting: boolean;
  /** What is wrong with the database, in words. */
  trouble: string | null;
  releases: PastRelease[];
}

/** How many releases everybody together may still start today, and when there is room again if there are none. */
export interface Limits {
  releases: number;
  left: number;
  next_at: string | null;
}

export interface Room {
  /** Changes when the guardian was restarted. */
  boot: string;
  app: { name: string; about: string; serving: string };
  releases: Offer[];
  release: Release | null;
  watch_windows: number;
  limits: Limits;
  history: History;
}

/** What the page offers to ask with one press, once a release has ended like this. */
export const QUESTIONS: Partial<Record<ReleaseOutcome, string[]>> = {
  taken_back: ["Why did only some books fail?", "What should I change in the code?", "What else did this release change?", "Please roll it back now"],
  never_served: ["Why did it not start?", "What should I change to make it start?"],
  kept: ["What did this release change?"],
  good: ["What did this release change?"],
};

export const isGoing = (r: Release | null | undefined): boolean => !!r && r.phase !== "ended";
export const versionOf = (r: Release, role: Role) => (role === "v1" ? r.from_version : r.version);

export const RELEASE_OUTCOME: Record<ReleaseOutcome, string> = {
  taken_back: "Taken back, recovered",
  kept: "Kept",
  good: "Good, not kept",
  never_served: "Never served",
  stopped: "Stopped, no result",
  interrupted: "Interrupted, no result",
  needs_person: "Unresolved, needs a person",
};

/** How the release stands, in one sentence. The first thing on the page. `mine` is true for whoever started it. */
export function describeRelease(r: Release, watch: number, mine = false): string {
  const [old, next] = [r.from_version, r.version];
  const last = r.windows.at(-1);
  const checked = r.windows.filter((w) => w.judged && w.serving === "v2");
  const bad = checked.filter((w) => w.verdict === "breach").length;
  switch (r.phase) {
    case "starting":
      return `Getting both places ready for ${next}. For visitors nothing changes yet.`;
    case "deploying":
      return `Render is starting ${next}. Visitors stay on ${old}.`;
    case "learning":
      return `${next} is up. First I measure what normal looks like, and visitors stay on ${old}.`;
    case "watching": {
      const done = checked.length;
      if (last?.judged && last.state === "suspect") return `${next} had a bad check. Visitors are still on it, and I am watching closely.`;
      if (done === 0) return `Visitors get ${next}. The first check is under way.`;
      return `Visitors get ${next}. ${done < watch ? `${done} of ${watch}` : done} checks done, ${bad > 0 ? `${bad} of them bad` : "and all is well"}.`;
    }
    case "deciding":
      if (r.question?.answered) return `${mine ? "Thank you" : "The answer is there"}. Visitors get ${next} until the check that is under way is over, and then I do what ${mine ? "you" : "it"} said.`;
      return `Visitors get ${next}, and it was good in ${bad > 0 ? `${checked.length - bad} of ${checked.length}` : `all ${checked.length}`} checks. ${mine ? "Do you want to keep it?" : "The person who started it now says whether to keep it."}`;
    case "recovering":
      return `${next} went bad. Everyone is back on ${old}, and I am checking that it is well.`;
    case "explaining":
      if (r.outcome === "needs_person") return `${old} is not well either. This needs a person.`;
      if (r.outcome === "never_served") return `${next} never reached a visitor, who all stayed on ${old}. The helper is reading what was recorded.`;
      return `${next} was taken back, and ${old} is well again. The helper is reading what was recorded.`;
    case "ended":
      break;
  }
  // In the past tense: this is also read long after, when visitors may have yet another version.
  const visitors = r.thread.some((e) => e.kind === "switch") ? `Visitors went back to ${old}.` : `No visitor was ever sent to ${next}.`;
  switch (r.outcome) {
    case "taken_back":
      return `${next} was taken back. Visitors got ${old} again, and it was checked.`;
    case "kept":
      return `${next} stayed good, and it was kept. From then on, visitors got ${next}.`;
    case "good":
      return `${next} stayed good, but it was not kept. Visitors went back to ${old}.`;
    case "never_served":
      return `${next} never reached a visitor. ${old} was serving the whole time.`;
    case "needs_person":
      return `${old} was not well either. This needs a person.`;
    case "interrupted":
      return `The guardian was restarted in the middle of this release, so there is no result. ${visitors}`;
    default:
      return `The release stopped, so there is no result. ${visitors}`;
  }
}

const side = (name: string, s: CheckSide) => `${s.errors} of ${s.requests} requests to ${name} failed, p95 ${formatMs(s.p95_ms).replace(" ", "\u00a0")}`;

/** One check in words, under the picture. */
export function describeCheck(r: Release, w: ReleaseCheck | undefined): string {
  if (!w) return !isGoing(r) ? "It ended before the first check, so there is nothing to compare." : r.phase === "learning" ? "The first check is under way." : "Test requests start once the new version is up.";
  const [now, other] = w.serving === "v1" ? (["v1", "v2"] as const) : (["v2", "v1"] as const);
  const both = [now, other].filter((role) => w.sides[role].requests > 0).map((role) => `${side(versionOf(r, role), w.sides[role])}.`);
  const single = w.trouble.map((t) => (t.errors > 0 ? `On ${t.route}, ${t.errors} of the last ${t.requests} requests failed.` : `${t.route} is slow, with a p95 of ${formatMs(t.p95_ms).replace(" ", "\u00a0")} over its last ${t.requests} requests.`));
  const measured = `Check ${w.idx}: ${[...both, ...single].join(" ")}`;
  if (!w.judged) return `${measured} I was still learning what normal looks like.`;
  const verdict = { breach: `That is a bad check for ${versionOf(r, now)}.`, healthy: `That is a good check for ${versionOf(r, now)}.`, no_data: "Too few answers to judge." }[w.verdict];
  return `${measured} ${verdict}`;
}

/** 84 seconds as "1:24". */
export const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
