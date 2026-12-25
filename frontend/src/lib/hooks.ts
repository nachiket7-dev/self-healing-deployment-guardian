import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "./api";

export const useScenarios = () => useQuery({ queryKey: ["scenarios"], queryFn: api.scenarios });
export const useConfig = () => useQuery({ queryKey: ["config"], queryFn: api.config });
export const useRuns = () => useQuery({ queryKey: ["runs"], queryFn: api.runs });
export const useRun = (id: number) => useQuery({ queryKey: ["run", id], queryFn: () => api.run(id) });
export const useIncidents = () => useQuery({ queryKey: ["incidents"], queryFn: api.incidents });

export function useRunScenario() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ scenario, seed }: { scenario: string; seed?: number }) => api.runScenario(scenario, seed),
    onSuccess: () => qc.invalidateQueries(),
  });
}

export const useEvaluate = () => useMutation({ mutationFn: (seeds: number) => api.evaluate(seeds) });

export function useReset() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: api.reset, onSuccess: () => qc.invalidateQueries() });
}
