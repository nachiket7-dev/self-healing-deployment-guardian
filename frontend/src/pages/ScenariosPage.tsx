import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { RunBadge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { DataState, EmptyState } from "@/components/ui/DataState";
import { NumberField } from "@/components/ui/Field";
import { PageHeader } from "@/components/ui/PageHeader";
import { Panel } from "@/components/ui/Panel";
import { SkeletonRows } from "@/components/ui/Skeleton";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/Table";
import { announce } from "@/lib/announce";
import { OUTCOME_LABEL, formatDateTime, formatSeconds, modeLabel } from "@/lib/format";
import { useRunScenario, useRuns, useScenarios } from "@/lib/hooks";
import { MAX_SEED, parseSeed } from "@/lib/seed";
import type { Run } from "@/lib/types";
import { useUrlState } from "@/lib/useUrlState";

export function ScenariosPage() {
  const navigate = useNavigate();
  const scenarios = useScenarios();
  const runs = useRuns();
  const run = useRunScenario();
  const [urlSeed, setUrlSeed] = useUrlState("seed", "42");
  const [draft, setDraft] = useState<string | null>(null); // what is typed while it is not a valid seed
  const seedText = draft ?? urlSeed;
  const seed = parseSeed(seedText);
  const [runningAll, setRunningAll] = useState(false);
  const live = runs.data?.find((r) => r.status === "running");

  const starting = (scenario: string, mode: Run["mode"]) => run.isPending && !runningAll && run.variables?.scenario === scenario && (run.variables.mode ?? "virtual") === mode;
  function start(scenario: string, mode: Run["mode"]) {
    if (seed !== null) run.mutate({ scenario, seed, mode }, { onSuccess: (r) => navigate(`/runs/${r.id}`) });
  }

  function changeSeed(text: string) {
    const valid = parseSeed(text) !== null;
    setDraft(valid ? null : text);
    if (valid) setUrlSeed(text);
  }

  async function runAll() {
    if (seed === null) return;
    setRunningAll(true);
    try {
      const ended: Run[] = [];
      for (const s of scenarios.data ?? []) ended.push(await run.mutateAsync({ scenario: s.name, seed }));
      announce(`${ended.length} scenarios have run. ${ended.filter((r) => r.matches_expected).length} ended as expected.`);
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
            <NumberField label="Seed" name="seed" value={seedText} min={0} max={MAX_SEED} onChange={(e) => changeSeed(e.target.value)} aria-invalid={seed === null || undefined} aria-describedby={seed === null ? "seed-error" : undefined} />
            <Button variant="primary" onClick={runAll} busy={runningAll} disabled={!scenarios.data || seed === null}>
              Run all scenarios
            </Button>
          </>
        }
      />
      {seed === null && (
        <p id="seed-error" role="alert" className="mb-4 text-sm text-bad sm:text-right">
          The seed must be a whole number from 0 to {MAX_SEED}.
        </p>
      )}
      {run.isError && (
        <p role="alert" className="mb-4 text-bad">
          {run.error.message}
        </p>
      )}
      <p role="status" className="mb-4 max-w-[80ch] text-sm text-muted empty:hidden">
        {live && (
          <>
            {live.title} is running live now, and only one can run at a time. <Link to={`/runs/${live.id}`} className="text-ink underline underline-offset-4">Watch it</Link>
          </>
        )}
      </p>
      <div className="space-y-6">
        <Panel title="All scenarios" description="Run simulates the whole incident at once. Run live sends real HTTP requests for about half a minute, and you watch it happen.">
          <DataState query={scenarios} skeleton={<SkeletonRows rows={6} label="Loading scenarios" />}>
            {(list) => (
              <Table caption="Scenarios and the outcome the guardian should reach">
                <THead>
                  <TR>
                    <TH>Scenario</TH>
                    <TH>What should happen</TH>
                    <TH>
                      <span className="visually-hidden">Run</span>
                    </TH>
                  </TR>
                </THead>
                <TBody>
                  {list.map((s) => (
                    <TR key={s.name}>
                      <TD head className="max-w-[52ch]">
                        <span className="text-ink">{s.title}</span>
                        <span className="mt-0.5 block text-sm text-muted">{s.description}</span>
                      </TD>
                      <TD label="What should happen" className="text-ink-2">{OUTCOME_LABEL[s.expected_outcome]}</TD>
                      <TD>
                        <span className="flex gap-2 sm:justify-end">
                          <Button aria-label={`Run ${s.title}`} busy={starting(s.name, "virtual")} disabled={seed === null} onClick={() => start(s.name, "virtual")}>
                            Run
                          </Button>
                          <Button aria-label={`Run live: ${s.title}`} busy={starting(s.name, "live")} disabled={seed === null || !!live} onClick={() => start(s.name, "live")}>
                            Run live
                          </Button>
                        </span>
                      </TD>
                    </TR>
                  ))}
                </TBody>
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
                <THead>
                  <TR>
                    <TH>Run</TH>
                    <TH>Outcome</TH>
                    <TH>As expected</TH>
                    <TH className="text-right">Detection delay</TH>
                    <TH className="text-right">Time to recovery</TH>
                    <TH>Saved</TH>
                  </TR>
                </THead>
                <TBody>
                  {list.map((r) => (
                    <TR key={r.id}>
                      <TD head>
                        <Link to={`/runs/${r.id}`} aria-label={`${r.title}, seed ${r.seed}, ${modeLabel(r)}, run ${r.id}`} className="text-ink">
                          {r.title}
                        </Link>{" "}
                        <span className="num font-outlier text-muted">
                          seed {r.seed}, {modeLabel(r)}
                        </span>
                      </TD>
                      <TD label="Outcome">
                        <RunBadge status={r.status} outcome={r.outcome} />
                      </TD>
                      <TD label="As expected" className={r.matches_expected === null ? "text-muted" : r.matches_expected ? "text-ok" : "text-bad"}>{r.status === "running" ? "Not yet" : r.matches_expected === null ? "No result" : r.matches_expected ? "Yes" : "No"}</TD>
                      <TD label="Detection delay" className="num text-right font-outlier">{formatSeconds(r.summary.detection_delay_s)}</TD>
                      <TD label="Time to recovery" className="num text-right font-outlier">{formatSeconds(r.summary.time_to_recovery_s)}</TD>
                      <TD label="Saved" className="num font-outlier text-ink-2">{formatDateTime(r.created_at)}</TD>
                    </TR>
                  ))}
                </TBody>
              </Table>
            )}
          </DataState>
        </Panel>
      </div>
    </>
  );
}
