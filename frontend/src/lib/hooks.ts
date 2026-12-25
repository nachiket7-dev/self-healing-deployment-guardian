import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "./api";
import { runTuning, type Settings } from "./tuning";
import type { Run, Tunable } from "./types";

export const useScenarios = () => useQuery({ queryKey: ["scenarios"], queryFn: api.scenarios });
export const useConfig = () => useQuery({ queryKey: ["config"], queryFn: api.config });
/** Both keep reading while a live run is going, and stop by themselves when it ends. */
export const useRuns = () => useQuery({ queryKey: ["runs"], queryFn: api.runs, refetchInterval: (q) => (q.state.data?.some((r) => r.status === "running") ? 2000 : false) });
export const useRun = (id: number) => useQuery({ queryKey: ["run", id], queryFn: () => api.run(id), refetchInterval: (q) => (q.state.data?.status === "running" ? 1000 : false) });
export const useIncidents = () => useQuery({ queryKey: ["incidents"], queryFn: api.incidents });

export function useRunScenario() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ scenario, seed, mode }: { scenario: string; seed?: number; mode?: Run["mode"] }) => api.runScenario(scenario, seed, mode),
    onSuccess: () => qc.invalidateQueries(),
  });
}

export const useEvaluate = () => useMutation({ mutationFn: (seeds: number) => api.evaluate(seeds) });

/** The rules that can be tuned, with the default policy they belong to. */
export const useTuningRules = () =>
  useQuery({
    queryKey: ["tuning-rules"],
    queryFn: async () => {
      const [rules, config] = await Promise.all([api.tunable(), api.config()]);
      return { rules, config };
    },
  });
export const useTuning = () => useMutation({ mutationFn: (v: { settings: Settings; rules: Tunable[]; seeds: number }) => runTuning(v.settings, v.rules, v.seeds) });

export function useReset() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: api.reset, onSuccess: () => qc.invalidateQueries() });
}
