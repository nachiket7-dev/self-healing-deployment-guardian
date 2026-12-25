import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { EmptyState, ErrorState } from "@/components/ui/DataState";
import { SelectField } from "@/components/ui/Field";
import { PageHeader } from "@/components/ui/PageHeader";
import { Panel } from "@/components/ui/Panel";
import { SkeletonRows } from "@/components/ui/Skeleton";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/Table";
import { announce } from "@/lib/announce";
import { OUTCOME_LABEL, formatAgg } from "@/lib/format";
import { useEvaluate } from "@/lib/hooks";

export function EvaluationPage() {
  const evaluate = useEvaluate();
  const [seeds, setSeeds] = useState("20");
  const result = evaluate.data;
  function run() {
    if (evaluate.isPending) return;
    announce("Running the evaluation.");
    evaluate.mutate(Number(seeds), {
      onSuccess: ({ rows }) => {
        const right = rows.filter((r) => r.matches_expected === r.seeds).length;
        const wrong = rows.reduce((sum, r) => sum + r.false_rollbacks, 0);
        announce(`${right} of ${rows.length} scenarios ended as they should in every run. ${wrong} false rollback${wrong === 1 ? "" : "s"}.`);
      },
    });
  }
  return (
    <>
      <PageHeader
        title="Evaluation"
        description="Every scenario over many seeded runs, in virtual time: how fast faults are caught, how fast recovery is verified, and whether anything rolled back that should not have."
        actions={
          <>
            <SelectField
              label="Seeds"
              name="seeds"
              value={seeds}
              onChange={(e) => setSeeds(e.target.value)}
              options={["10", "20", "50", "100"].map((v) => ({ value: v, label: v }))}
            />
            <Button variant="primary" busy={evaluate.isPending} onClick={run}>
              Run evaluation
            </Button>
          </>
        }
      />
      <div data-results role="region" aria-label="Results" className="space-y-6 outline-none">
        <Panel title="Results per scenario">
          {evaluate.isPending && <SkeletonRows rows={6} label="Running the evaluation" />}
          {evaluate.isError && <ErrorState error={evaluate.error} onRetry={run} />}
          {!evaluate.isPending && !evaluate.isError && !result && (
            <EmptyState
              title="No evaluation yet"
              body="Run it to see detection delay, recovery time and false rollbacks as a mean and spread over seeded runs."
              action={
                <Button onClick={run}>
                  Run evaluation
                </Button>
              }
            />
          )}
          {result && !evaluate.isPending && (
            <>
              <Table caption="Results per scenario over seeded runs">
                <THead>
                  <TR>
                    <TH>Scenario</TH>
                    <TH>Right outcome</TH>
                    <TH className="text-right">Rollbacks</TH>
                    <TH className="text-right">False rollbacks</TH>
                    <TH className="text-right">Detection delay</TH>
                    <TH className="text-right">Time to recovery</TH>
                  </TR>
                </THead>
                <TBody>
                  {result.rows.map((r) => (
                    <TR key={r.scenario}>
                      <TD head>
                        <span className="text-ink">{r.title}</span>
                        <span className="block text-sm text-muted">Should end: {OUTCOME_LABEL[r.expected_outcome].toLowerCase()}</span>
                      </TD>
                      <TD label="Right outcome" className={r.matches_expected === r.seeds ? "num font-outlier text-ok" : "num font-outlier text-bad"}>
                        {r.matches_expected} of {r.seeds}
                      </TD>
                      <TD label="Rollbacks" className="num text-right font-outlier">{r.rollbacks}</TD>
                      <TD label="False rollbacks" className={r.false_rollbacks === 0 ? "num text-right font-outlier text-ok" : "num text-right font-outlier text-bad"}>{r.false_rollbacks}</TD>
                      <TD label="Detection delay" className="num text-right font-outlier">{formatAgg(r.detection_delay_s)}</TD>
                      <TD label="Time to recovery" className="num text-right font-outlier">{formatAgg(r.time_to_recovery_s)}</TD>
                    </TR>
                  ))}
                </TBody>
              </Table>
              <p className="mt-4 max-w-[70ch] text-sm text-muted">
                {result.seeds} seeds per scenario, {result.config.window_seconds} second windows, a rollback after {result.config.breach_windows} breaching windows in a row or {result.config.flap_breaches} of the last {result.config.flap_span}. Times are mean ± spread. These are simulated runs against a sandbox demo service. They show the control logic works, not how it would behave in production.
              </p>
            </>
          )}
        </Panel>
        {result && !evaluate.isPending && (
          <Panel title="Anomaly score (advisory)" description="When the thresholds and the anomaly score each first flagged the fault, both measured from the moment it started.">
            <Table caption="The anomaly score compared with the thresholds, per scenario">
              <THead>
                <TR>
                  <TH>Scenario</TH>
                  <TH className="text-right">First bad window</TH>
                  <TH className="text-right">First anomaly alert</TH>
                  <TH className="text-right">False alerts per run</TH>
                </TR>
              </THead>
              <TBody>
                {result.rows.map((r) => (
                  <TR key={r.scenario}>
                    <TD head className="text-ink">{r.title}</TD>
                    <TD label="First bad window" className="num text-right font-outlier">{formatAgg(r.first_breach_delay_s)}</TD>
                    <TD label="First anomaly alert" className="num text-right font-outlier">{formatAgg(r.anomaly_first_alert_delay_s)}</TD>
                    <TD label="False alerts per run" className="num text-right font-outlier">{r.anomaly_false_alert_windows.mean?.toFixed(2) ?? "n/a"}</TD>
                  </TR>
                ))}
              </TBody>
            </Table>
            <p className="mt-4 max-w-[70ch] text-sm text-muted">
              A false alert is a high score in a window with no fault, averaged over the runs. One bad window is not a rollback: the guardian waits for the breach to last. The anomaly score never triggers an action.
            </p>
          </Panel>
        )}
      </div>
    </>
  );
}
