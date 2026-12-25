import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { OutcomeBadge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { DataState, EmptyState } from "@/components/ui/DataState";
import { NumberField } from "@/components/ui/Field";
import { PageHeader } from "@/components/ui/PageHeader";
import { Panel } from "@/components/ui/Panel";
import { SkeletonRows } from "@/components/ui/Skeleton";
import { Table, TD, TH } from "@/components/ui/Table";
import { OUTCOME_LABEL, formatDateTime, formatSeconds } from "@/lib/format";
import { useRunScenario, useRuns, useScenarios } from "@/lib/hooks";
import { useUrlState } from "@/lib/useUrlState";

export function ScenariosPage() {
  const navigate = useNavigate();
  const scenarios = useScenarios();
  const runs = useRuns();
  const run = useRunScenario();
  const [seedText, setSeed] = useUrlState("seed", "42");
  const seed = Number.isFinite(Number(seedText)) ? Number(seedText) : 42;
  const [runningAll, setRunningAll] = useState(false);

  async function runAll() {
    setRunningAll(true);
    try {
      for (const s of scenarios.data ?? []) await run.mutateAsync({ scenario: s.name, seed });
    } finally {
      setRunningAll(false);
    }
  }

  return (
    <>
      <PageHeader
        title="Scenarios"
        description="Each scenario releases v2 next to v1 and scripts what goes wrong. Run one to watch the guardian respond."
        actions={
          <>
            <NumberField label="Seed" name="seed" value={seedText} min={0} onChange={(e) => setSeed(e.target.value)} />
            <Button variant="primary" onClick={runAll} busy={runningAll} disabled={!scenarios.data}>
              Run all scenarios
            </Button>
          </>
        }
      />
      {run.isError && (
        <p role="alert" className="mb-4 text-bad">
          {run.error.message}
        </p>
      )}
      <div className="space-y-6">
        <Panel>
          <DataState query={scenarios} skeleton={<SkeletonRows rows={6} label="Loading scenarios" />}>
            {(list) => (
              <Table caption="Scenarios and the outcome the guardian should reach">
                <thead>
                  <tr>
                    <TH>Scenario</TH>
                    <TH>What should happen</TH>
                    <TH>
                      <span className="visually-hidden">Run</span>
                    </TH>
                  </tr>
                </thead>
                <tbody>
                  {list.map((s) => (
                    <tr key={s.name}>
                      <TD className="max-w-[52ch]">
                        <span className="text-ink">{s.title}</span>
                        <span className="mt-0.5 block text-sm text-muted">{s.description}</span>
                      </TD>
                      <TD className="text-ink-2">{OUTCOME_LABEL[s.expected_outcome]}</TD>
                      <TD className="text-right">
                        <Button
                          busy={run.isPending && run.variables?.scenario === s.name}
                          onClick={() => run.mutate({ scenario: s.name, seed }, { onSuccess: (r) => navigate(`/runs/${r.id}`) })}
                        >
                          Run
                        </Button>
                      </TD>
                    </tr>
                  ))}
                </tbody>
              </Table>
            )}
          </DataState>
        </Panel>
        <Panel title="Runs">
          <DataState
            query={runs}
            skeleton={<SkeletonRows rows={4} label="Loading runs" />}
            isEmpty={(d) => d.length === 0}
            empty={<EmptyState title="No runs yet" body="Run a scenario above. Each run takes a moment and is saved here." />}
          >
            {(list) => (
              <Table caption="Saved scenario runs and how they ended">
                <thead>
                  <tr>
                    <TH>Run</TH>
                    <TH>Outcome</TH>
                    <TH>As expected</TH>
                    <TH className="text-right">Detection delay</TH>
                    <TH className="text-right">Time to recovery</TH>
                    <TH>Saved</TH>
                  </tr>
                </thead>
                <tbody>
                  {list.map((r) => (
                    <tr key={r.id}>
                      <TD>
                        <Link to={`/runs/${r.id}`} className="text-ink">
                          {r.title}
                        </Link>{" "}
                        <span className="num font-outlier text-muted">
                          seed {r.seed}, {r.mode}
                        </span>
                      </TD>
                      <TD>
                        <OutcomeBadge outcome={r.outcome} />
                      </TD>
                      <TD className={r.matches_expected ? "text-ok" : "text-bad"}>{r.matches_expected ? "Yes" : "No"}</TD>
                      <TD className="num text-right font-outlier">{formatSeconds(r.summary.detection_delay_s)}</TD>
                      <TD className="num text-right font-outlier">{formatSeconds(r.summary.time_to_recovery_s)}</TD>
                      <TD className="num font-outlier text-ink-2">{formatDateTime(r.created_at)}</TD>
                    </tr>
                  ))}
                </tbody>
              </Table>
            )}
          </DataState>
        </Panel>
      </div>
    </>
  );
}
