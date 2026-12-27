import { Link, useSearchParams } from "react-router-dom";

import { ReleaseBadge } from "@/components/ui/Badge";
import { EmptyState } from "@/components/ui/DataState";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/Table";
import { formatOwnTime } from "@/lib/format";
import type { History } from "@/lib/release";

/** Every release that is over, the newest first. Each opens in the same view as the last one. */
export function PastReleases({ history, open }: { history: History; open?: number }) {
  const [params] = useSearchParams();
  const all = history.releases;
  const address = (id: number) => {
    const to = new URLSearchParams(params);
    to.set("release", String(id));
    return { search: to.toString() };
  };
  return (
    <>
      {history.trouble && <p role="alert" className="mb-4 max-w-[80ch] text-bad">{history.trouble}</p>}
      {all.length === 0 ? (
        !history.trouble && <EmptyState title="No past releases yet" body="Every release is listed here once it is over." />
      ) : (
        <Table caption="Past releases, the newest first">
          <THead>
            <TR>
              <TH>Release</TH>
              <TH>From</TH>
              <TH>Began</TH>
              <TH>How it ended</TH>
            </TR>
          </THead>
          <TBody>
            {all.map((r, i) => (
              <TR key={r.id} data-part="row">
                <TD head>
                  <Link to={address(r.id)} aria-current={r.id === open || undefined} className="inline-block py-1 aria-[current]:font-medium">
                    <span className="num">{r.version}</span>, {r.title.toLowerCase()}
                    <span className="visually-hidden">{`, ${formatOwnTime(r.started_at)}, ${i + 1} of ${all.length}`}</span>
                  </Link>
                </TD>
                <TD label="From" className="num font-outlier text-ink-2">{r.from_version}</TD>
                <TD label="Began" className="num font-outlier text-ink-2">{formatOwnTime(r.started_at)}</TD>
                <TD label="How it ended"><ReleaseBadge outcome={r.outcome} /></TD>
              </TR>
            ))}
          </TBody>
        </Table>
      )}
      {!history.lasting && <p className="mt-4 text-sm text-muted">This guardian has no database yet, so it forgets these when it is restarted, and also which version was kept.</p>}
    </>
  );
}
