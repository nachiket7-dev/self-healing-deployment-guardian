import type { ReactNode } from "react";

import { cn } from "@/lib/cn";
import { OUTCOME_LABEL, STATE_LABEL, STATUS_LABEL } from "@/lib/format";
import { RELEASE_OUTCOME, type ReleaseOutcome } from "@/lib/release";
import type { GuardState, Outcome, RunStatus } from "@/lib/types";

type Tone = "neutral" | "ok" | "bad" | "cool" | "person";

const TONES: Record<Tone, string> = {
  neutral: "bg-paper-3 text-ink-2",
  ok: "bg-ok-soft text-ok",
  bad: "bg-bad-soft text-bad",
  cool: "bg-cool-soft text-cool",
  person: "bg-accent-soft text-accent",
};

export function Badge({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) {
  return <span className={cn("inline-flex items-center rounded-pill px-2 py-0.5 text-sm font-medium whitespace-nowrap", TONES[tone])}>{children}</span>;
}

const OUTCOME_TONE: Record<Outcome, Tone> = { none: "neutral", dismissed: "neutral", resolved: "ok", unresolved: "bad", open: "person" };
export const OutcomeBadge = ({ outcome }: { outcome: Outcome }) => <Badge tone={OUTCOME_TONE[outcome]}>{OUTCOME_LABEL[outcome]}</Badge>;

const STATUS_TONE: Record<Exclude<RunStatus, "finished">, Tone> = { running: "cool", failed: "bad", interrupted: "neutral" };
/** How a run stands. Its outcome is only shown once it has finished, so a cut-off run never looks like a healthy one. */
export const RunBadge = ({ status, outcome }: { status: RunStatus; outcome: Outcome }) =>
  status === "finished" ? <OutcomeBadge outcome={outcome} /> : <Badge tone={STATUS_TONE[status]}>{STATUS_LABEL[status]}</Badge>;

const STATE_TONE: Record<GuardState, Tone> = { healthy: "ok", suspect: "person", rollback: "bad", verifying: "cool", resolved: "ok", unresolved: "bad" };
export const StateBadge = ({ state }: { state: GuardState }) => <Badge tone={STATE_TONE[state]}>{STATE_LABEL[state]}</Badge>;

const RELEASE_TONE: Record<ReleaseOutcome, Tone> = { taken_back: "ok", kept: "ok", good: "ok", never_served: "neutral", stopped: "neutral", interrupted: "neutral", needs_person: "bad" };
/** What a release without an end is doing: it goes on, it waits for this person or for somebody else, or it is only a recording. */
export type ReleaseNow = "going" | "yours" | "theirs" | "recorded";
const NOW: Record<ReleaseNow, [Tone, string]> = { going: ["cool", "Going on now"], yours: ["person", "Needs your answer"], theirs: ["person", "Waits for an answer"], recorded: ["neutral", "Recorded"] };

/** How a real release ended, or what it is doing now. */
export function ReleaseBadge({ outcome, now = "going" }: { outcome: ReleaseOutcome | null; now?: ReleaseNow }) {
  if (outcome) return <Badge tone={RELEASE_TONE[outcome]}>{RELEASE_OUTCOME[outcome]}</Badge>;
  return <Badge tone={NOW[now][0]}>{NOW[now][1]}</Badge>;
}
