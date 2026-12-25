import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { SeriesChart, type Marker } from "@/components/charts/SeriesChart";
import { StateStrip } from "@/components/charts/StateStrip";
import { Timeline } from "@/components/domain/Timeline";
import { OutcomeBadge, StateBadge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { DataState } from "@/components/ui/DataState";
import { PageHeader } from "@/components/ui/PageHeader";
import { Panel } from "@/components/ui/Panel";
import { SkeletonRows } from "@/components/ui/Skeleton";
import { Stat, StatRow } from "@/components/ui/Stat";
import { Table, TD, TH } from "@/components/ui/Table";
import { DISAGREEMENT_LABEL, formatMs, formatPercent, formatSeconds, windowState } from "@/lib/format";
import { describeRun } from "@/lib/describe";
import { useRun } from "@/lib/hooks";
import type { RunDetail } from "@/lib/types";

function RunView({ run }: { run: RunDetail }) {
  const last = run.windows.length - 1;
  const [upTo, setUpTo] = useState(last);
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    if (!playing) return;
    const timer = setInterval(() => {
      setUpTo((u) => {
        if (u >= last) {
          setPlaying(false);
          return u;
        }
        return u + 1;
      });
    }, 450);
    return () => clearInterval(timer);
  }, [playing, last]);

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
  const latencyLimit = Math.max(cfg.latency_multiple * run.baseline.p95_ms, cfg.latency_floor_ms);

  return (
    <>
      <p className="mb-3 text-sm">
        <Link to="/" className="inline-flex items-center text-ink-2 pointer-coarse:h-11">
          Back to scenarios
        </Link>
      </p>
      <PageHeader
        title={run.title}
        description={run.description}
        actions={
          <>
            <Button onClick={() => { setUpTo(0); setPlaying(true); }} busy={playing}>
              Replay
            </Button>
            <label className="flex items-center gap-2 text-sm whitespace-nowrap text-muted max-sm:w-full">
              Show up to window
              <input
                type="range"
                min={0}
                max={last}
                value={upTo}
                onChange={(e) => { setPlaying(false); setUpTo(Number(e.target.value)); }}
                aria-valuetext={`Window ${upTo} of ${last}`}
                className="w-40 accent-accent pointer-coarse:h-11 max-sm:w-auto max-sm:min-w-0 max-sm:flex-1"
              />
              <span className="num w-12 font-outlier text-ink-2">{upTo}/{last}</span>
            </label>
          </>
        }
      />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="min-w-0 space-y-6">
          <Panel>
            <div role="group" aria-label="Outcome" className="mb-5">
              <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <span className="text-sm text-muted">Outcome</span>
                <OutcomeBadge outcome={run.outcome} />
              </p>
              <p className="mt-2 max-w-[70ch] text-ink-2">{describeRun(run)}</p>
            </div>
            <StatRow>
              <Stat label="Detection delay" value={formatSeconds(run.summary.detection_delay_s)} tone="cool" note="Fault start to confirmed breach" />
              <Stat label="Time to recovery" value={formatSeconds(run.summary.time_to_recovery_s)} tone="cool" note="Rollback to verified recovery" />
              <Stat label="Rolled back" value={run.summary.rolled_back ? "Yes" : "No"} />
            </StatRow>
          </Panel>
          <Panel title="State after each window" description="Which version served the window, and what the guardian decided.">
            <StateStrip windows={run.windows} upTo={upTo} />
          </Panel>
          <Panel title="Health signals" description="Dots mark windows that breached a threshold. The dashed line is the limit.">
            <div className="space-y-4">
              <SeriesChart
                title="p95 latency by window"
                yLabel="p95 latency"
                values={run.windows.map((w) => (w.requests > 0 ? w.p95_ms : null))}
                breaches={breaches}
                limit={{ value: latencyLimit, label: `limit ${formatMs(latencyLimit)}` }}
                markers={markers}
                format={formatMs}
                upTo={upTo}
              />
              <SeriesChart
                title="Error rate by window"
                yLabel="Error rate"
                values={run.windows.map((w) => (w.requests > 0 ? w.error_rate : null))}
                breaches={breaches}
                limit={{ value: cfg.error_rate_limit, label: `limit ${formatPercent(cfg.error_rate_limit)}` }}
                format={(v) => formatPercent(v)}
                upTo={upTo}
              />
            </div>
          </Panel>
          <Panel title="Anomaly score (advisory)" description="An Isolation Forest trained on healthy windows. It is shown for comparison and never triggers an action.">
            {scored ? (
              <SeriesChart
                title="Anomaly score by window"
                yLabel="Anomaly score"
                values={run.windows.map((w) => w.anomaly_score)}
                breaches={highAnomaly}
                limit={{ value: cfg.anomaly_high, label: `high from ${cfg.anomaly_high}` }}
                format={(v) => v.toFixed(2)}
                yMax={1}
                upTo={upTo}
              />
            ) : (
              <p className="text-ink-2">The anomaly score was switched off for this run. The thresholds decided on their own, as they always do.</p>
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
            <Timeline events={run.events.filter((e) => e.window_index <= upTo)} />
          </Panel>
          <Panel title="The rules that were applied">
            <dl className="m-0 grid grid-cols-[1fr_auto] gap-x-6 gap-y-2 text-sm">
              {(
                [
                  ["Baseline p95 latency", formatMs(run.baseline.p95_ms)],
                  ["Latency limit", formatMs(latencyLimit)],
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
            <thead>
              <tr>
                <TH>Window</TH>
                <TH>Served by</TH>
                <TH className="text-right">Requests</TH>
                <TH className="text-right">Error rate</TH>
                <TH className="text-right">p95</TH>
                <TH>Verdict</TH>
                <TH>State</TH>
                <TH className="text-right">Anomaly</TH>
              </tr>
            </thead>
            <tbody>
              {run.windows.filter((w) => w.idx <= upTo).map((w) => (
                <tr key={w.idx}>
                  <TD className="num font-outlier">{w.idx}</TD>
                  <TD className="num font-outlier text-ink-2">{w.version}</TD>
                  <TD className="num text-right font-outlier">{w.requests}</TD>
                  <TD className="num text-right font-outlier">{formatPercent(w.error_rate, 1)}</TD>
                  <TD className="num text-right font-outlier">{formatMs(w.p95_ms)}</TD>
                  <TD className={w.verdict === "breach" ? "text-bad" : "text-ink-2"} title={w.reasons.join(" ")}>
                    {w.judged ? { healthy: "Healthy", breach: "Breach", no_data: "No data" }[w.verdict] : "Baseline"}
                  </TD>
                  <TD>
                    <StateBadge state={windowState(w)} />
                  </TD>
                  <TD className="num text-right font-outlier text-ink-2">{w.anomaly_score === null ? "n/a" : w.anomaly_score.toFixed(2)}</TD>
                </tr>
              ))}
            </tbody>
          </Table>
        </div>
      </details>
    </>
  );
}

export function RunDetailPage() {
  const id = Number(useParams().id);
  const run = useRun(id);
  return (
    <DataState query={run} skeleton={<SkeletonRows rows={6} label="Loading run" />}>
      {(r) => <RunView run={r} />}
    </DataState>
  );
}
