import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { focusOn } from "@/components/charts/focus";
import { SeriesChart, type Marker } from "@/components/charts/SeriesChart";
import { StateStrip } from "@/components/charts/StateStrip";
import { Topology } from "@/components/charts/Topology";
import { Timeline } from "@/components/domain/Timeline";
import { RunBadge, StateBadge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { DataState } from "@/components/ui/DataState";
import { PageHeader } from "@/components/ui/PageHeader";
import { Panel } from "@/components/ui/Panel";
import { SkeletonRows } from "@/components/ui/Skeleton";
import { Stat, StatRow } from "@/components/ui/Stat";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/Table";
import { announce } from "@/lib/announce";
import { DISAGREEMENT_LABEL, formatMs, formatPercent, formatSeconds, formatSpeed, verdictLabel, windowState } from "@/lib/format";
import { describeRun, describeWindow } from "@/lib/describe";
import { useRun } from "@/lib/hooks";
import type { RunDetail, WindowRow } from "@/lib/types";

function RunView({ run }: { run: RunDetail }) {
  const running = run.status === "running";
  const last = run.windows.length - 1;
  const [picked, setPicked] = useState<number | null>(null); // null follows the run to its latest window
  const upTo = running || picked === null ? last : picked;
  const [playing, setPlaying] = useState(false);
  const [pointed, setPointed] = useState<number | null>(null); // the window under the pointer, or tapped
  /** The one window that every part of the page marks. Without a pointer it is where the slider or the replay is. */
  const focus = pointed !== null && pointed <= upTo ? pointed : picked === null ? null : upTo;
  const linked = { focus, onFocus: setPointed };

  useEffect(() => {
    if (!playing) return;
    const timer = setInterval(() => {
      setPicked((u) => {
        if (u === null || u >= last) {
          setPlaying(false);
          return null;
        }
        return u + 1;
      });
    }, 450);
    return () => clearInterval(timer);
  }, [playing, last]);

  // Say what happens during a replay, but not every window: it would still be talking when the replay is over.
  const replayed = useRef(false);
  useEffect(() => {
    if (playing) {
      const labels = run.events.filter((e) => e.window_index === upTo).map((e) => e.label);
      if (labels.length > 0) announce(`Window ${upTo}. ${labels.join(". ")}.`);
    } else if (replayed.current && picked === null) announce("The replay is over.");
    replayed.current = playing;
  }, [playing, upTo, picked, run.events]);
  const canContinue = picked !== null && picked < last;
  function play() {
    setPointed(null);
    if (!playing && !canContinue) setPicked(0);
    setPlaying(!playing);
  }

  const cfg = run.config;
  const rollback = run.windows.find((w) => w.action === "rollback");
  const resolved = run.events.find((e) => e.kind === "resolved");
  const unusual = run.events.find((e) => e.kind === "unusual_traffic");
  const markers: Marker[] = [
    { x: run.deploy_window, label: "v2 deployed", tone: "cool" },
    ...(run.fault_start_window !== null && !unusual ? [{ x: run.fault_start_window, label: "Fault starts", tone: "bad" as const }] : []),
    ...(unusual ? [{ x: unusual.window_index, label: "Unusual traffic", tone: "muted" as const }] : []),
    ...(rollback ? [{ x: rollback.idx, label: "Rolled back", tone: "bad" as const }] : []),
    ...(resolved ? [{ x: resolved.window_index, label: "Verified", tone: "ok" as const }] : []),
  ];
  const breaches = run.windows.filter((w) => w.verdict === "breach").map((w) => w.idx);
  const scored = run.windows.some((w) => w.anomaly_score !== null);
  const highAnomaly = run.windows.filter((w) => (w.anomaly_score ?? 0) >= cfg.anomaly_high).map((w) => w.idx);
  const disagreements = run.windows.filter((w) => w.idx <= upTo && w.disagreement);
  const latencyLimit = run.baseline && Math.max(cfg.latency_multiple * run.baseline.p95_ms, cfg.latency_floor_ms);
  /** One value per window of the whole run, so a live chart fills in from the left instead of stretching. */
  const series = (value: (w: WindowRow) => number | null) => Array.from({ length: Math.max(run.total_windows, run.windows.length) }, (_, i) => (run.windows[i] ? value(run.windows[i]) : null));
  const verdict = (i: number) => verdictLabel(run.windows[i]);
  const spedUp = run.time_scale !== 1;
  const normalSpeed = (seconds: number | null) => (spedUp && seconds !== null ? `. ${formatSeconds(seconds / run.time_scale)} at normal speed` : "");

  return (
    <>
      <PageHeader
        title={run.title}
        description={run.description}
        actions={
          running ? (
            <p className="text-sm text-muted">
              Window <span className="num font-outlier text-ink-2">{run.windows.length}</span> of <span className="num font-outlier text-ink-2">{run.total_windows}</span>
            </p>
          ) : last > 0 && <>
            <Button onClick={play} className="min-w-22">{playing ? "Pause" : canContinue ? "Continue" : "Replay"}</Button>
            <div className="flex items-center gap-2 text-sm whitespace-nowrap text-muted max-sm:w-full">
              <label htmlFor="up-to">Show up to window</label>
              <input
                id="up-to"
                type="range"
                min={0}
                max={last}
                value={upTo}
                onChange={(e) => { setPlaying(false); setPointed(null); setPicked(Number(e.target.value)); }}
                aria-valuetext={describeWindow(run.windows[upTo])}
                className="w-40 accent-accent pointer-coarse:h-11 max-sm:w-auto max-sm:min-w-0 max-sm:flex-1"
              />
              <span aria-hidden="true" className="num w-12 font-outlier text-ink-2">{upTo}/{last}</span>
            </div>
          </>
        }
      />
      {spedUp && (
        <p className="mb-5 max-w-[80ch] text-sm text-ink-2">
          A live run at {formatSpeed(run.time_scale)} speed, over real HTTP. A {formatSeconds(cfg.window_seconds / run.time_scale)} window lasts {formatSeconds(cfg.window_seconds)} here, and every latency and limit is shrunk the same way.
        </p>
      )}
      <div className="grid gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="min-w-0 space-y-6">
          <Panel>
            <div role="group" aria-label="Outcome" className="mb-5">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <h2 className="text-sm leading-normal font-normal tracking-normal text-muted">Outcome</h2>
                <RunBadge status={run.status} outcome={run.outcome} />
              </div>
              <p role="status" className="mt-2 max-w-[70ch] text-ink-2">{describeRun(run)}</p>
            </div>
            <StatRow>
              <Stat label="Detection delay" value={formatSeconds(run.summary.detection_delay_s)} tone="cool" note={`Fault start to confirmed breach${normalSpeed(run.summary.detection_delay_s)}`} />
              <Stat label="Time to recovery" value={formatSeconds(run.summary.time_to_recovery_s)} tone="cool" note={`Rollback to verified recovery${normalSpeed(run.summary.time_to_recovery_s)}`} />
              <Stat label="Rolled back" value={run.summary.rolled_back ? "Yes" : "No"} />
            </StatRow>
          </Panel>
          <Panel title="Traffic and state" description="Dots are requests, closer together when there are more. Below, one cell per window shows which version served it and what the guardian decided.">
            <Topology windows={run.windows} upTo={running || playing ? upTo : (focus ?? upTo)} moving={running || playing} />
            <h3 className="mt-5 mb-2">State after each window</h3>
            <StateStrip windows={run.windows} upTo={upTo} total={run.total_windows} {...linked} />
          </Panel>
          <Panel title="Health signals" description="Dots mark windows that breached a threshold. The dashed line is the limit. Point at a window, or move the slider, to mark it on the whole page.">
            {run.windows.length === 0 ? <SkeletonRows rows={5} label="Waiting for the first window" /> : <div className="space-y-4">
              <SeriesChart
                title="p95 latency by window"
                yLabel="p95 latency"
                values={series((w) => (w.requests > 0 ? w.p95_ms : null))}
                breaches={breaches}
                limit={latencyLimit ? { value: latencyLimit, label: `limit ${formatMs(latencyLimit)}` } : undefined}
                markers={markers}
                format={formatMs}
                upTo={upTo}
                noteFor={verdict}
                {...linked}
              />
              <SeriesChart
                title="Error rate by window"
                yLabel="Error rate"
                values={series((w) => (w.requests > 0 ? w.error_rate : null))}
                breaches={breaches}
                limit={{ value: cfg.error_rate_limit, label: `limit ${formatPercent(cfg.error_rate_limit)}` }}
                format={(v) => formatPercent(v)}
                formatExact={(v) => formatPercent(v, 1)}
                upTo={upTo}
                noteFor={verdict}
                {...linked}
              />
            </div>}
          </Panel>
          <Panel title="Anomaly score (advisory)" description="An Isolation Forest trained on healthy windows. It is shown for comparison and never triggers an action.">
            {scored ? (
              <SeriesChart
                title="Anomaly score by window"
                yLabel="Anomaly score"
                values={series((w) => w.anomaly_score)}
                breaches={highAnomaly}
                limit={{ value: cfg.anomaly_high, label: `high from ${cfg.anomaly_high}` }}
                format={(v) => v.toFixed(2)}
                yMax={1}
                upTo={upTo}
                noteFor={(i) => (highAnomaly.includes(i) ? "High" : "")}
                {...linked}
              />
            ) : (
              <p className="text-ink-2">{running ? "Scores start once the guardian has learned what normal looks like." : <>The anomaly score was switched off for this run. The thresholds decided on their own, as they always do.</>}</p>
            )}
            {scored && (
              <div className="mt-4">
                <h3 className="mb-2">Where the score and the thresholds disagree</h3>
                {disagreements.length === 0 ? (
                  <p className="text-ink-2">So far they agreed on every window.</p>
                ) : (
                  <ul className="m-0 list-none space-y-1 p-0 text-sm text-ink-2">
                    {disagreements.map((w) => (
                      <li key={w.idx}>
                        <span className="num font-outlier text-ink">Window {w.idx}</span>: {DISAGREEMENT_LABEL[w.disagreement!]}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}
          </Panel>
        </div>
        <div className="min-w-0 space-y-6">
          <Panel title="Timeline" description="What happened, in order, and why.">
            <Timeline events={run.events.filter((e) => e.window_index <= upTo)} {...linked} />
          </Panel>
          <Panel title="The rules that were applied">
            <dl className="m-0 grid grid-cols-[1fr_auto] gap-x-6 gap-y-2 text-sm">
              {(
                [
                  ["Baseline p95 latency", run.baseline ? formatMs(run.baseline.p95_ms) : "learning"],
                  ["Latency limit", latencyLimit ? formatMs(latencyLimit) : "learning"],
                  ["Error rate limit", formatPercent(cfg.error_rate_limit)],
                  ["No answer counts as an error after", formatMs(cfg.request_timeout_ms)],
                  ["Breaching windows in a row to roll back", String(cfg.breach_windows)],
                  ["Or, if the fault comes and goes", `${cfg.flap_breaches} of ${cfg.flap_span}`],
                  ["Healthy windows to clear a suspect", String(cfg.clear_windows)],
                  ["Healthy windows to verify recovery", String(cfg.verify_windows)],
                  ["Windows allowed for recovery", String(cfg.verify_timeout_windows)],
                  ["Window length", formatSeconds(cfg.window_seconds)],
                ] as [string, string][]
              ).map(([k, v]) => (
                <div key={k} className="contents">
                  <dt className="text-muted">{k}</dt>
                  <dd className="num m-0 text-right font-outlier text-ink-2">{v}</dd>
                </div>
              ))}
            </dl>
          </Panel>
        </div>
      </div>
      <details className="mt-6 rounded-card border border-rule bg-paper-2">
        <summary className="cursor-pointer px-4 py-3 text-ink">All windows and the reasons behind each verdict</summary>
        <div className="px-4 pb-4">
          <Table stack={false} caption="Every window with its verdict, state and anomaly score">
            <THead>
              <TR>
                <TH>Window</TH>
                <TH>Served by</TH>
                <TH className="text-right">Requests</TH>
                <TH className="text-right">Error rate</TH>
                <TH className="text-right">p95</TH>
                <TH>Verdict</TH>
                <TH>State</TH>
                <TH className="text-right">Anomaly</TH>
                <TH>Reasons</TH>
              </TR>
            </THead>
            <TBody>
              {run.windows.filter((w) => w.idx <= upTo).map((w) => (
                <TR key={w.idx} data-part="row" data-window={w.idx} data-focus={w.idx === focus} className="data-[focus=true]:bg-paper-3" {...focusOn(w.idx, setPointed)}>
                  <TD head className="num font-outlier">{w.idx}</TD>
                  <TD className="num font-outlier text-ink-2">{w.version}</TD>
                  <TD className="num text-right font-outlier">{w.requests}</TD>
                  <TD className="num text-right font-outlier">{formatPercent(w.error_rate, 1)}</TD>
                  <TD className="num text-right font-outlier">{formatMs(w.p95_ms)}</TD>
                  <TD className={w.verdict === "breach" ? "text-bad" : "text-ink-2"}>
                    {verdictLabel(w)}
                  </TD>
                  <TD>
                    <StateBadge state={windowState(w)} />
                  </TD>
                  <TD className="num text-right font-outlier text-ink-2">{w.anomaly_score === null ? "n/a" : w.anomaly_score.toFixed(2)}</TD>
                  <TD className="min-w-[32ch] whitespace-normal! text-ink-2">{w.reasons.join(" ") || "None"}</TD>
                </TR>
              ))}
            </TBody>
          </Table>
        </div>
      </details>
    </>
  );
}

export function RunDetailPage() {
  const { id } = useParams();
  const run = useRun(Number(id));
  return (
    <>
      <p className="mb-3 text-sm">
        <Link to="/" className="inline-flex items-center text-ink-2 pointer-coarse:h-11">
          Back to scenarios
        </Link>
      </p>
      {!run.data && <PageHeader title={`Run ${id}`} />}
      <DataState query={run} skeleton={<SkeletonRows rows={6} label="Loading run" />}>
        {(r) => <RunView run={r} />}
      </DataState>
    </>
  );
}
