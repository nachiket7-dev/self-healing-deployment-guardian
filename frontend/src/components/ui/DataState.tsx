import type { UseQueryResult } from "@tanstack/react-query";
import type { MouseEvent, ReactNode } from "react";

import { handOver } from "@/lib/announce";
import { Button } from "./Button";
import { SkeletonRows } from "./Skeleton";

/** The buttons in these states go away when they are pressed. Links look after themselves. */
const leaving = (e: MouseEvent<HTMLElement>) => {
  if ((e.target as HTMLElement).closest("button")) handOver(e.currentTarget);
};

export function EmptyState({ title, body, action }: { title: string; body: string; action?: ReactNode }) {
  return (
    <div onClick={leaving} className="flex flex-col items-start gap-3 py-8">
      <h3>{title}</h3>
      <p className="text-ink-2">{body}</p>
      {action}
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: Error; onRetry?: () => void }) {
  return (
    <div role="alert" onClick={leaving} className="flex flex-col items-start gap-3 py-8">
      <h3 className="text-bad">This didn’t load</h3>
      <p className="max-w-[60ch] text-ink-2">{error.message}</p>
      {onRetry && (
        <Button variant="secondary" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  );
}

interface Props<T> {
  query: UseQueryResult<T, Error>;
  /** Shape of what is loading. Defaults to table-like rows. */
  skeleton?: ReactNode;
  isEmpty?: (data: T) => boolean;
  /** What belongs here, and the one action that fills it. */
  empty?: ReactNode;
  children: (data: T) => ReactNode;
}

/** Shown over content that is still there, when refreshing it failed. */
export function StaleNote({ error, onRetry }: { error: Error; onRetry?: () => void }) {
  return (
    <div role="alert" onClick={leaving} className="mb-4 flex flex-wrap items-center gap-x-3 gap-y-2 text-sm text-bad">
      <p>This is the last version that loaded. {error.message}</p>
      {onRetry && (
        <Button variant="quiet" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  );
}

/**
 * Every region that loads data has four states: loading, empty, error, full.
 * Wrap each fetch in this so none of them gets forgotten. When a refresh fails, what was there stays.
 */
export function DataState<T>({ query, skeleton, isEmpty, empty, children }: Props<T>) {
  if (query.isPending) return <>{skeleton ?? <SkeletonRows />}</>;
  if (query.data === undefined) return <ErrorState error={query.error!} onRetry={() => query.refetch()} />;
  return (
    <>
      {query.isError && <StaleNote error={query.error} onRetry={() => query.refetch()} />}
      {isEmpty?.(query.data) && empty ? empty : children(query.data)}
    </>
  );
}
