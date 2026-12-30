import { useState } from "react";

import { SeriesChart } from "@/components/charts/SeriesChart";
import { StateStrip } from "@/components/charts/StateStrip";
import { Topology } from "@/components/charts/Topology";
import { TradeoffChart } from "@/components/charts/TradeoffChart";
import { Timeline } from "@/components/domain/Timeline";
import { DecisionList } from "@/components/release/Decisions";
import { PastReleases } from "@/components/release/PastReleases";
import { Advice } from "@/components/release/Recorded";
import { AskBox, KeepQuestion, KeyField, NextStep, StartRelease } from "@/components/release/ReleaseForms";
import { ReleasePicture } from "@/components/release/ReleasePicture";
import { Thread, type Said } from "@/components/release/Thread";
import { Judged } from "@/components/release/WhatWasWrong";
import { Badge, OutcomeBadge, ReleaseBadge, RunBadge, StateBadge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { EmptyState, ErrorState, StaleNote } from "@/components/ui/DataState";
import { NumberField, SelectField, SettingField } from "@/components/ui/Field";
import { FilterTabs } from "@/components/ui/FilterTabs";
import { PageHeader } from "@/components/ui/PageHeader";
import { Panel } from "@/components/ui/Panel";
import { ReplayControls } from "@/components/ui/ReplayControls";
import { SkeletonRows } from "@/components/ui/Skeleton";
import { Stat, StatRow } from "@/components/ui/Stat";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/Table";
import { formatMs, verdictLabel } from "@/lib/format";
import data from "@/lib/mock-data.json";
import type { Recording } from "@/lib/recording";
import recording from "@/lib/recordings/1.0-1.2.json";
import followed from "@/lib/recordings/1.0-1.2a.json";
import declined from "@/lib/recordings/1.0-1.3.json";
import type { Decided, History, Offer, Phase, Release, ReleaseOutcome, Suggestion } from "@/lib/release";
import { compare } from "@/lib/truth";
import { tradeoff } from "@/lib/tuning";
import type { Evaluation, GuardState, Outcome, RunDetail } from "@/lib/types";

/**
 * Living style guide at /design (development only). Build or change a component here first, in every
 * state, then use it on a screen. Point coding tools at this page and at DESIGN.md.
 */
const SAMPLE = (data.runs as unknown as Record<string, RunDetail>).hard_fault;

const BOTH = (data.runs as unknown as Record<string, RunDetail>).fault_in_both_versions;
const ROLLBACK = SAMPLE.windows.findIndex((w) => w.action === "rollback");
const FLOW = [
  { title: "Healthy", run: SAMPLE, upTo: SAMPLE.deploy_window, moving: false },
  { title: "Breaching", run: SAMPLE, upTo: ROLLBACK, moving: false },
  { title: "Rolled back, verifying", run: SAMPLE, upTo: ROLLBACK + 1, moving: false },
  { title: "Recovery verified", run: SAMPLE, upTo: SAMPLE.windows.length - 1, moving: false },
  { title: "Unresolved, v1 is failing too", run: BOTH, upTo: BOTH.windows.length - 1, moving: false },
  { title: "Before the first window", run: { ...SAMPLE, windows: [] }, upTo: -1, moving: false },
  { title: "During a replay or a live run", run: SAMPLE, upTo: SAMPLE.deploy_window, moving: true },
];

/** The recorded broken release as it was at the last moment of a phase. */
function moment(phase: Phase, more: Partial<Release> = {}): Release {
  const { at_s: _, windows, facts: __, ...frame } = recording.frames.filter((f) => f.phase === phase).at(-1)!;
  return { ...recording.release, ...frame, id: 1, windows: recording.release.windows.slice(0, windows), ...more } as unknown as Release;
}
const ENDED = moment("ended");
const OFFERS = recording.room.releases as Offer[];
/** What the helper answers to somebody who wants to repair the code. */
const REPAIR: Said[] = [
  { who: "you", text: "What should I change to make it work?", kind: "question", facts: [] },
  {
    who: "helper",
    text: "Use an empty text for a book that has no subtitle. Then the page of every book can be shown.",
    kind: "answer",
    facts: ["l1"],
    edits: [{ key: "e1", kind: "edit", title: "book_page.py", lines: ['-    subtitle = book["subtitle"].strip()', '+    subtitle = (book["subtitle"] or "").strip()'] }],
  },
];
const JUDGED = [
  { title: "All of them right", found: compare({ ...ENDED, blamed: "c1" })! },
  { title: "Taken back by mistake, and the wrong file named", found: compare({ ...ENDED, version: "1.1", blamed: "c1" })! },
  { title: "It is not recorded what the helper blamed", found: compare(ENDED)! },
  { title: "Kept, although it was broken", found: compare({ ...ENDED, outcome: "kept", thread: [] })! },
  { title: "Cut short", found: compare({ ...ENDED, outcome: "interrupted", thread: [] })! },
];
const RELEASES = [
  { title: "Starting", r: moment("deploying") },
  { title: "Learning what is normal", r: moment("learning") },
  { title: "Failing, visitors still on it", r: moment("watching") },
  { title: "Taken back, being checked", r: moment("recovering") },
  { title: "Taken back and checked", r: ENDED },
  { title: "The old version is not well either", r: moment("ended", { outcome: "needs_person" }) },
  { title: "Kept, the old version gets no visitors", r: moment("ended", { outcome: "kept", serving: recording.release.version }) },
];
const ASKED = { version: "1.1", from_version: "1.0", question: { id: 1, left_s: 172, answered: false } };
const [BROKEN, FOLLOWED, DECLINED] = [recording, followed, declined] as unknown as Recording[];
const SUGGESTED = { ...BROKEN.frames.at(-1)!.suggestion!, answer: null, led_to: null };
const NEXT_STEPS: { title: string; suggestion: Suggestion; busy?: boolean; error?: string }[] = [
  { title: "The AI suggests a release", suggestion: SUGGESTED },
  { title: "It suggests to stay", suggestion: { ...SUGGESTED, advice: "stay" } },
  { title: "The guardian suggests the same version again", suggestion: { ...SUGGESTED, who: "guardian", step: "release 1.2 again", version: "1.2", why: "It was good, and nobody said whether to keep it." } },
  { title: "The answer is on its way", suggestion: SUGGESTED, busy: true },
  { title: "Refused", suggestion: SUGGESTED, error: "That suggestion does not count any more. Another release was started since, or I was restarted." },
];
const IN_A_RECORDING: { title: string; suggestion: Suggestion; next?: { to: string; version: string } }[] = [
  { title: "In a recording, before the answer", suggestion: SUGGESTED },
  { title: "In a recording, it was done", suggestion: { ...SUGGESTED, answer: "yes" }, next: { to: "", version: "1.2a" } },
  { title: "In a recording, it was declined", suggestion: { ...SUGGESTED, answer: "no" } },
  { title: "In a recording, it was to stay, and that was declined", suggestion: { ...SUGGESTED, advice: "stay", answer: "yes" }, next: { to: "", version: "1.2a" } },
];
const byOwner = (decided: Decided[] = []) => decided.map((d) => (d.who === "visitor" ? { ...d, who: "owner" as const } : d));
const nobodyAnswered: Decided = { at_s: 335, who: "guardian", what: "Go back to 1.0", why: "Nobody answered in time." };
const DECISIONS = [
  { title: "By you, and what followed", mine: true, decided: BROKEN.release.decided, next: { to: "", version: "1.2a" } },
  { title: "By somebody else, who declined", decided: DECLINED.release.decided },
  { title: "By the owner, and nobody answered", decided: [...byOwner(FOLLOWED.release.decided).slice(0, -1), nobodyAnswered], before: { to: "", version: "1.2" } },
];
const PAST: History = {
  lasting: true,
  trouble: null,
  releases: (["taken_back", "kept", "never_served", "interrupted", "needs_person"] as ReleaseOutcome[]).map((outcome, i) => ({ ...ENDED, id: 5 - i, outcome })),
};
const HISTORIES: { title: string; history: History }[] = [
  { title: "Empty", history: { ...PAST, releases: [] } },
  { title: "The database does not answer", history: { ...PAST, releases: [], trouble: "The database could not be used (TimeoutError). Releases from before the last restart are missing here." } },
  { title: "Full, without a database", history: { ...PAST, lasting: false } },
];

const SWEEP = Object.values(data.tuning as unknown as Record<string, Evaluation>);
const TRADEOFF = tradeoff({ settings: {}, seeds: 20, sweep: SWEEP, base: SWEEP[2], yours: SWEEP[1] }, "hard_fault");

const SWATCHES: { token: string; role: string }[] = [
  { token: "paper", role: "Ground" },
  { token: "paper-2", role: "Panels" },
  { token: "paper-3", role: "Deepest step: tracks, hover" },
  { token: "ink", role: "Text" },
  { token: "ink-2", role: "Secondary text" },
  { token: "muted", role: "Labels and captions" },
  { token: "rule", role: "Hairlines" },
  { token: "rule-2", role: "Timeline spine, strong hairline" },
  { token: "field", role: "The line round a field" },
  { token: "accent", role: "A person is needed or acting: Suspect, primary action" },
  { token: "accent-soft", role: "Selected background" },
  { token: "cool", role: "What was measured: series, verifying" },
  { token: "cool-soft", role: "Measured badge background" },
  { token: "ok", role: "Healthy, resolved, passed" },
  { token: "bad", role: "Breach, rollback, unresolved" },
];

/** Shows how the parts of the run page mark one window together. */
function LinkedSample() {
  const [focus, setFocus] = useState<number | null>(ROLLBACK);
  const linked = { focus, onFocus: (i: number | null) => setFocus(i ?? ROLLBACK) };
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <div className="min-w-0 space-y-6">
        <StateStrip windows={SAMPLE.windows} upTo={SAMPLE.windows.length - 1} {...linked} />
        <SeriesChart
          title="Sample p95 latency with one window marked"
          yLabel="p95 latency"
          values={SAMPLE.windows.map((w) => w.p95_ms)}
          breaches={SAMPLE.windows.filter((w) => w.verdict === "breach").map((w) => w.idx)}
          format={formatMs}
          noteFor={(i) => verdictLabel(SAMPLE.windows[i])}
          {...linked}
        />
      </div>
      <Timeline events={SAMPLE.events} {...linked} />
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return <Panel title={title}>{children}</Panel>;
}

export function DesignSystemPage() {
  const [tab, setTab] = useState("all");
  return (
    <>
      <PageHeader title="Design system" description="Every component in every state, with the tokens behind them. Sample data from a real simulated run." />
      <div className="space-y-6">
        <Section title="Colour tokens">
          <ul className="m-0 grid list-none grid-cols-1 gap-3 p-0 sm:grid-cols-2 lg:grid-cols-3">
            {SWATCHES.map((s) => (
              <li key={s.token} className="flex items-center gap-3">
                <span aria-hidden="true" className="size-9 shrink-0 rounded-pill border border-rule-2" style={{ backgroundColor: `var(--color-${s.token})` }} />
                <span className="min-w-0">
                  <span className="num block font-outlier text-sm text-ink">--color-{s.token}</span>
                  <span className="block text-sm text-muted">{s.role}</span>
                </span>
              </li>
            ))}
          </ul>
        </Section>

        <Section title="Type">
          <div className="space-y-3">
            <h1>Page title in Host Grotesk</h1>
            <h2>Panel title</h2>
            <h3>Small heading</h3>
            <p className="text-ink-2">Body text at 16 pixels, in a measure under 65 characters so lines stay easy to read.</p>
            <p className="text-sm text-muted">Label or caption, one step smaller, sentence case, never capitals.</p>
            <p className="num font-outlier text-2xl text-cool">15.0 s and 412 ms in the measured face</p>
          </div>
        </Section>

        <Section title="Controls">
          <div className="flex flex-wrap items-center gap-3">
            <Button variant="primary">Primary</Button>
            <Button>Secondary</Button>
            <Button variant="quiet">Quiet</Button>
            <Button disabled>Disabled</Button>
            <Button busy>Working</Button>
            <NumberField label="Seed" name="ds-seed" defaultValue={42} />
            <NumberField label="Refused seed" name="ds-seed-bad" defaultValue={-1} aria-invalid />
            <SelectField label="Seeds" name="ds-seeds" options={[{ value: "20", label: "20" }, { value: "50", label: "50" }]} />
          </div>
          <div className="mt-5 grid gap-x-8 gap-y-5 sm:grid-cols-2">
            <SettingField label="Error limit" name="ds-setting" unit="%" defaultText="5" note="A window with more errors than this is bad." defaultValue={5} />
            <SettingField label="Bad windows in a row" name="ds-setting-bad" defaultText="3" note="" error="Use a whole number from 1 to 10." defaultValue={0} />
          </div>
          <div className="mt-4">
            <FilterTabs label="Example filter" value={tab} onChange={setTab} options={[{ value: "all", label: "All", count: 6 }, { value: "resolved", label: "Resolved", count: 2 }, { value: "unresolved", label: "Unresolved", count: 1 }]} />
          </div>
        </Section>

        <Section title="Badges">
          <div className="flex flex-wrap gap-2">
            {(["none", "dismissed", "resolved", "unresolved", "open"] as Outcome[]).map((o) => <OutcomeBadge key={o} outcome={o} />)}
            {(["healthy", "suspect", "rollback", "verifying", "resolved", "unresolved"] as GuardState[]).map((s) => <StateBadge key={s} state={s} />)}
            {(["running", "failed", "interrupted"] as const).map((s) => <RunBadge key={s} status={s} outcome="none" />)}
            {([null, "taken_back", "kept", "good", "never_served", "stopped", "interrupted", "needs_person"] as (ReleaseOutcome | null)[]).map((o) => <ReleaseBadge key={o ?? "going"} outcome={o} />)}
            {(["yours", "theirs", "recorded"] as const).map((now) => <ReleaseBadge key={now} outcome={null} now={now} />)}
            <Badge>Neutral</Badge>
          </div>
        </Section>

        <Section title="Stats">
          <StatRow>
            <Stat label="Detection delay" value="15 s" tone="cool" note="Fault start to confirmed breach" />
            <Stat label="Time to recovery" value="15 s" tone="cool" />
            <Stat label="False rollbacks" value="0" tone="ok" />
            <Stat label="Unresolved" value="1" tone="bad" />
          </StatRow>
        </Section>

        <Section title="Traffic diagram">
          <p className="mb-4 text-sm text-muted">The dots only move while a replay or a live run is going. With reduced motion there are no dots, and the line is thicker.</p>
          <div className="grid gap-x-8 gap-y-6 lg:grid-cols-2">
            {FLOW.map((f) => (
              <div key={f.title} className="min-w-0">
                <h3 className="mb-2">{f.title}</h3>
                <Topology windows={f.run.windows} upTo={f.upTo} moving={f.moving} />
              </div>
            ))}
          </div>
        </Section>

        <Section title="Release picture">
          <p className="mb-4 text-sm text-muted">Both versions get the same test requests. Colour is only for the version that visitors get.</p>
          <div className="grid gap-x-8 gap-y-6 lg:grid-cols-2">
            {RELEASES.map((x) => (
              <div key={x.title} className="min-w-0">
                <h3 className="mb-2">{x.title}</h3>
                <ReleasePicture release={x.r} />
              </div>
            ))}
          </div>
        </Section>

        <Section title="Thread">
          <p className="mb-4 text-sm text-muted">The guardian writes from fixed rules. The AI has its own name and a dashed line, and says how sure it is. One entry is still under way.</p>
          <Thread entries={[...ENDED.thread, { ...ENDED.thread.at(-1)!, seq: 99, text: "Looking in the record.", pending: true, facts: [], basis: null }]} facts={ENDED.facts} />
        </Section>

        <Section title="Release forms">
          <h3 className="mb-3">Refused, because somebody else was quicker</h3>
          <StartRelease offers={OFFERS} first="1.2" limits={{ releases: 20, left: 13, next_at: null }} busy={false} error="Release 1.1 is still going. Wait for it to end." onStart={() => undefined} />
          <h3 className="mt-10 mb-3">Nothing is left for today</h3>
          <StartRelease offers={OFFERS.slice(0, 1)} limits={{ releases: 20, left: 0, next_at: "2026-12-28T09:30:00+00:00" }} busy={false} onStart={() => undefined}>
            <KeyField value="" onChange={() => undefined} />
          </StartRelease>
        </Section>

        <Section title="Keep it, or not?">
          <p className="mb-4 text-sm text-muted">The one thing in a release that is left to a person: the one who started it. Without an answer, the guardian goes back.</p>
          <div className="grid gap-x-8 gap-y-6 lg:grid-cols-2">
            <div className="min-w-0"><h3 className="mb-2">Asked</h3><KeepQuestion release={ASKED} busy={false} onAnswer={() => undefined} /></div>
            <div className="min-w-0"><h3 className="mb-2">Refused</h3><KeepQuestion release={ASKED} busy={false} error="That question is no longer open. Something changed since it was asked." onAnswer={() => undefined} /></div>
          </div>
        </Section>

        <Section title="What to do next">
          <p className="mb-4 text-sm text-muted">What was suggested once a release is over, for the one who started it. The primary is what was suggested, and the other button is always there. A yes counts once. In a recording it was answered long ago.</p>
          <div className="grid gap-x-8 gap-y-8 lg:grid-cols-2">
            {NEXT_STEPS.map(({ title, ...props }) => (
              <div key={title} className="min-w-0"><h3 className="mb-2">{title}</h3><NextStep release={ENDED} busy={false} {...props} onAnswer={() => undefined} /></div>
            ))}
            <div className="min-w-0">
              <h3 className="mb-2">A limit is reached</h3>
              <NextStep release={ENDED} suggestion={SUGGESTED} busy={false} error="5 releases a day are the most for one internet connection. The next one is possible in 3 hours." onAnswer={() => undefined}>
                <KeyField value="" onChange={() => undefined} />
              </NextStep>
            </div>
            {IN_A_RECORDING.map(({ title, suggestion, next }) => (
              <div key={title} className="min-w-0"><h3 className="mb-2">{title}</h3><Advice release={{ ...ENDED, suggestion }} next={next} /></div>
            ))}
          </div>
        </Section>

        <Section title="Who decided what">
          <p className="mb-4 text-sm text-muted">The short record of a release. An AI is never in it, because it decides nothing. Releases from before this was written down have none.</p>
          <div className="grid gap-x-8 gap-y-8 lg:grid-cols-2">
            {DECISIONS.map((x) => (
              <div key={x.title} className="min-w-0"><h3 className="mb-3">{x.title}</h3><DecisionList {...x} /></div>
            ))}
          </div>
        </Section>

        <Section title="Past releases">
          <div className="space-y-8">
            {HISTORIES.map((x) => (
              <div key={x.title}>
                <h3 className="mb-2">{x.title}</h3>
                <PastReleases history={x.history} />
              </div>
            ))}
          </div>
        </Section>

        <Section title="State strip">
          <StateStrip windows={SAMPLE.windows} upTo={SAMPLE.windows.length - 1} />
          <h3 className="mt-6 mb-2">While a live run is going</h3>
          <StateStrip windows={SAMPLE.windows.slice(0, 12)} upTo={11} total={SAMPLE.total_windows} />
        </Section>

        <div className="grid gap-6 lg:grid-cols-2">
          <Panel title="Series chart">
            <SeriesChart
              title="Sample p95 latency"
              yLabel="p95 latency"
              values={SAMPLE.windows.map((w) => w.p95_ms)}
              breaches={SAMPLE.windows.filter((w) => w.verdict === "breach").map((w) => w.idx)}
              limit={{ value: 400, label: "limit 400 ms" }}
              markers={[{ x: SAMPLE.deploy_window, label: "v2 deployed", tone: "cool" }, { x: SAMPLE.fault_start_window ?? 0, label: "Fault starts", tone: "bad" }, { x: 10, label: "Rolled back", tone: "bad" }, { x: 13, label: "Verified", tone: "ok" }]}
              format={formatMs}
            />
          </Panel>
          <Panel title="Timeline">
            <Timeline events={SAMPLE.events} />
          </Panel>
        </div>

        <Section title="One window marked everywhere">
          <p className="mb-4 text-sm text-muted">Point at a cell, the chart or an entry. The value stands above the chart, so nothing covers the data. On the run page the slider does the same for the keyboard.</p>
          <LinkedSample />
        </Section>

        <Section title="Trade-off chart">
          <TradeoffChart title="Sample trade-off: time to confirm a hard fault against good releases rolled back" points={TRADEOFF} />
        </Section>

        <Section title="Asking the helper">
          <div className="grid gap-x-8 gap-y-8 lg:grid-cols-2">
            <div className="min-w-0">
              <h3 className="mb-3">An answer, and the next one on its way</h3>
              <div className="mb-6"><Thread entries={[...(recording.answers[0] as Said[]).map((e) => ({ ...e, at_s: undefined })), { who: "helper", text: "I am reading the record.", kind: "quiet", facts: [], pending: true }]} facts={ENDED.facts} /></div>
              <AskBox going={false} busy suggested={["What else did this release change?"]} onAsk={async () => undefined} />
            </div>
            <div className="min-w-0">
              <h3 className="mb-3">It suggests a change of the code</h3>
              <Thread entries={REPAIR} facts={ENDED.facts} />
            </div>
            <div className="min-w-0">
              <h3 className="mb-3">A limit is reached</h3>
              <AskBox going={false} busy={false} error="20 questions a day are the most for one internet connection. The next one is possible in 3 hours." suggested={[]} onAsk={async () => undefined}>
                <KeyField value="wrong" error="That is not the key of this guardian." onChange={() => undefined} />
              </AskBox>
            </div>
          </div>
        </Section>

        <Section title="What was really wrong">
          <div className="grid gap-x-8 gap-y-8 lg:grid-cols-2">
            {JUDGED.map((x) => <div key={x.title} className="min-w-0"><h3 className="mb-3">{x.title}</h3><Judged found={x.found} /></div>)}
          </div>
        </Section>

        <Section title="Replay controls">
          <div className="space-y-4">
            {([["Playing", 4, true], ["Stopped by hand", 4, false], ["At its end", 14, false]] as const).map(([title, at, playing]) => (
              <div key={title}>
                <h3 className="mb-2">{title}</h3>
                <div className="flex flex-wrap items-center gap-x-4 gap-y-3"><ReplayControls label={`Time, ${title.toLowerCase()}`} at={at} end={14} place={at === 14 ? "1:21/1:21" : "0:31/1:21"} spoken="An example" playing={playing} onPlay={() => undefined} onMove={() => undefined} /></div>
              </div>
            ))}
          </div>
        </Section>

        <Section title="Table">
          <Table caption="Sample table">
            <THead><TR><TH>Scenario</TH><TH className="text-right">Detection delay</TH><TH>Outcome</TH></TR></THead>
            <TBody>
              <TR><TD head>Hard fault</TD><TD label="Detection delay" className="num text-right font-outlier">15.0 s</TD><TD label="Outcome"><OutcomeBadge outcome="resolved" /></TD></TR>
              <TR><TD head>Fault in both versions</TD><TD label="Detection delay" className="num text-right font-outlier">15.0 s</TD><TD label="Outcome"><OutcomeBadge outcome="unresolved" /></TD></TR>
            </TBody>
          </Table>
        </Section>

        <Section title="The four data states">
          <p className="mb-4 text-sm text-muted">Every region that loads data draws all four. Wrap fetches in DataState.</p>
          <div className="grid gap-6 md:grid-cols-2 xl:grid-cols-4">
            <div><h3 className="mb-2">Loading</h3><SkeletonRows rows={4} /></div>
            <div><h3 className="mb-2">Empty</h3><EmptyState title="No incidents yet" body="Run the hard fault scenario to create one." action={<Button variant="primary">Run scenario</Button>} /></div>
            <div><h3 className="mb-2">Error</h3><ErrorState error={new Error("Cannot reach the backend. Start it with uvicorn.")} onRetry={() => undefined} /></div>
            <div><h3 className="mb-2">Full</h3><p className="text-ink-2">The real content, as on the Incidents page.</p></div>
          </div>
          <h3 className="mt-6 mb-2">Full, but refreshing it failed</h3>
          <StaleNote error={new Error("Cannot reach the backend. Start it with uvicorn.")} onRetry={() => undefined} />
        </Section>
      </div>
    </>
  );
}
