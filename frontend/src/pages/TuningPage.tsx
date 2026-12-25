import type { FormEvent, ReactNode } from "react";
import { useSearchParams } from "react-router-dom";

import { TradeoffChart } from "@/components/charts/TradeoffChart";
import { Button } from "@/components/ui/Button";
import { DataState, EmptyState, ErrorState } from "@/components/ui/DataState";
import { SelectField, SettingField } from "@/components/ui/Field";
import { PageHeader } from "@/components/ui/PageHeader";
import { Panel } from "@/components/ui/Panel";
import { SkeletonRows } from "@/components/ui/Skeleton";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/Table";
import { announce } from "@/lib/announce";
import { OUTCOME_LABEL, formatAgg } from "@/lib/format";
import { useTuning, useTuningRules } from "@/lib/hooks";
import { compareText, faultRows, limitText, missedText, overruled, parseSetting, settingText, toText, tradeoff, type Settings, type TuningResult } from "@/lib/tuning";
import type { PolicyConfig, Tunable } from "@/lib/types";
import { useUrlState } from "@/lib/useUrlState";

/** Your number, with the default under it only where the two differ. */
function Beside({ yours, base }: { yours: ReactNode; base: ReactNode }) {
  return (
    <span>
      {yours}
      {yours !== base && <span className="block text-sm text-muted"><span className="font-body">default</span> {base}</span>}
    </span>
  );
}

function Results({ result, stale }: { result: TuningResult; stale: boolean }) {
  const [fault, setFault] = useUrlState("fault", "hard_fault");
  const faults = faultRows(result.yours);
  const shown = faults.find((r) => r.scenario === fault) ?? faults[0];
  const points = tradeoff(result, shown.scenario);
  const missed = missedText(points);
  return (
    <>
      <Panel title="Your settings beside the default" description="Where a number differs from the default, the default is shown under it.">
        <p className="mb-4 max-w-[70ch] text-ink-2">
          {compareText(result)}
        </p>
        {stale && <p className="mb-4 text-sm text-accent">You have changed the settings since this run. Run again to update it.</p>}
        <Table caption="Results per scenario with your settings, and the default where it differs">
          <THead>
            <TR>
              <TH>Scenario</TH>
              <TH className="text-right">Right outcome</TH>
              <TH className="text-right">False rollbacks</TH>
              <TH className="text-right">Detection delay</TH>
              <TH className="text-right">Time to recovery</TH>
            </TR>
          </THead>
          <TBody>
            {result.yours.rows.map((r, i) => {
              const base = result.base.rows[i];
              return (
                <TR key={r.scenario}>
                  <TD head>
                    <span className="text-ink">{r.title}</span>
                    <span className="block text-sm text-muted">Should end: {OUTCOME_LABEL[r.expected_outcome].toLowerCase()}</span>
                  </TD>
                  <TD label="Right outcome" className={r.matches_expected === r.seeds ? "num text-right font-outlier text-ok" : "num text-right font-outlier text-bad"}>
                    <Beside yours={`${r.matches_expected} of ${r.seeds}`} base={`${base.matches_expected} of ${base.seeds}`} />
                  </TD>
                  <TD label="False rollbacks" className={r.false_rollbacks === 0 ? "num text-right font-outlier text-ok" : "num text-right font-outlier text-bad"}>
                    <Beside yours={r.false_rollbacks} base={base.false_rollbacks} />
                  </TD>
                  <TD label="Detection delay" className="num text-right font-outlier">
                    <Beside yours={formatAgg(r.detection_delay_s)} base={formatAgg(base.detection_delay_s)} />
                  </TD>
                  <TD label="Time to recovery" className="num text-right font-outlier">
                    <Beside yours={formatAgg(r.time_to_recovery_s)} base={formatAgg(base.time_to_recovery_s)} />
                  </TD>
                </TR>
              );
            })}
          </TBody>
        </Table>
      </Panel>
      <Panel
        title="Speed against false rollbacks"
        description="Each dot is a number of bad windows in a row, with your other settings. Down and to the left is better."
        action={<SelectField label="Fault" name="fault" value={shown.scenario} onChange={(e) => setFault(e.target.value)} options={faults.map((r) => ({ value: r.scenario, label: r.title }))} />}
      >
        <TradeoffChart title={`${shown.title}: detection delay against good releases rolled back`} points={points} />
        {missed && <p className="mt-3 max-w-[70ch] text-sm text-bad">{missed}</p>}
        <p className="mt-3 max-w-[70ch] text-sm text-muted">
          {result.seeds} simulated runs of each scenario. The good releases include harmless blips of one and two windows, so the result depends on those lengths: a longer blip needs a higher number. These settings are only tried here. The guardian keeps using the defaults.
        </p>
      </Panel>
    </>
  );
}

function Tuning({ rules, config }: { rules: Tunable[]; config: PolicyConfig }) {
  const [params, setParams] = useSearchParams();
  const [seeds, setSeeds] = useUrlState("seeds", "20");
  const tuning = useTuning();

  const typed = (rule: Tunable) => params.get(rule.name) ?? toText(rule.name, rule.default);
  const values = rules.map((rule) => [rule.name, parseSetting(typed(rule), rule)] as const);
  const valid = values.every(([, value]) => value !== null);
  const settings = Object.fromEntries(values) as Settings;
  const ran = tuning.variables;
  const stale = !!ran && (ran.seeds !== Number(seeds) || rules.some((r) => ran.settings[r.name] !== settings[r.name]));

  /** What is typed goes straight in the URL, refused values too, so the box never fights the person typing. */
  function type(rule: Tunable, text: string) {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        if (text === toText(rule.name, rule.default)) next.delete(rule.name);
        else next.set(rule.name, text);
        return next;
      },
      { replace: true },
    );
  }
  function restore() {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        for (const r of rules) next.delete(r.name);
        return next;
      },
      { replace: true },
    );
    announce("The settings are back to the defaults.");
  }
  function run() {
    announce("Running every scenario with these settings.");
    tuning.mutate({ settings, rules, seeds: Number(seeds) }, { onSuccess: (result) => announce(compareText(result)) });
  }
  function submit(e: FormEvent) {
    e.preventDefault();
    if (valid && !tuning.isPending) run();
  }

  return (
    <div className="space-y-6">
      <form onSubmit={submit} noValidate>
        <Panel title="Settings">
          <div className="grid gap-x-8 gap-y-5 sm:grid-cols-2 lg:grid-cols-3">
            {rules.map((rule) => {
              const text = settingText(rule.name, config);
              return (
                <SettingField
                  key={rule.name}
                  name={rule.name}
                  label={text.label}
                  note={overruled(rule.name, settings) ?? text.note}
                  unit={text.unit}
                  defaultText={toText(rule.name, rule.default)}
                  error={parseSetting(typed(rule), rule) === null ? limitText(rule) : undefined}
                  value={typed(rule)}
                  min={toText(rule.name, rule.min)}
                  max={toText(rule.name, rule.max)}
                  step={rule.whole ? 1 : 0.1}
                  onChange={(e) => type(rule, e.target.value)}
                />
              );
            })}
          </div>
          <div className="mt-6 flex flex-wrap items-center gap-3">
            <Button type="submit" variant="primary" busy={tuning.isPending} disabled={!valid}>
              Compare with the default
            </Button>
            <SelectField label="Seeds" name="seeds" value={seeds} onChange={(e) => setSeeds(e.target.value)} options={["20", "50", "100"].map((v) => ({ value: v, label: v }))} />
            <Button variant="quiet" onClick={restore}>
              Back to the defaults
            </Button>
          </div>
        </Panel>
      </form>
      <div data-results role="region" aria-label="Results" className="space-y-6 outline-none">
      {tuning.isPending && (
        <Panel>
          <SkeletonRows rows={6} label="Running every scenario with these settings" />
        </Panel>
      )}
      {tuning.isError && (
        <Panel>
          <ErrorState error={tuning.error} onRetry={valid ? run : undefined} />
        </Panel>
      )}
      {tuning.isIdle && (
        <Panel>
          <EmptyState
            title="Nothing compared yet"
            body="Change a number above, then compare. You will see how much sooner a fault is caught, and how many good releases are rolled back for it."
            action={<Button onClick={run} disabled={!valid}>Compare</Button>}
          />
        </Panel>
      )}
      {tuning.isSuccess && <Results result={tuning.data} stale={stale} />}
      </div>
    </div>
  );
}

export function TuningPage() {
  const rules = useTuningRules();
  return (
    <>
      <PageHeader title="Policy tuning" description="Try other rules for when to roll back. Catching a fault sooner usually means rolling back more good releases by mistake." />
      <DataState query={rules} skeleton={<SkeletonRows rows={6} label="Loading the settings" />}>
        {(d) => <Tuning rules={d.rules} config={d.config} />}
      </DataState>
    </>
  );
}
