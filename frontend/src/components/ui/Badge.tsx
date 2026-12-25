import type { ReactNode } from "react";

import { cn } from "@/lib/cn";
import { OUTCOME_LABEL, STATE_LABEL } from "@/lib/format";
import type { GuardState, Outcome } from "@/lib/types";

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

const STATE_TONE: Record<GuardState, Tone> = { healthy: "ok", suspect: "person", rollback: "bad", verifying: "cool", resolved: "ok", unresolved: "bad" };
export const StateBadge = ({ state }: { state: GuardState }) => <Badge tone={STATE_TONE[state]}>{STATE_LABEL[state]}</Badge>;
