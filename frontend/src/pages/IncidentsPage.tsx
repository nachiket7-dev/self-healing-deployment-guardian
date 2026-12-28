import { Link } from "react-router-dom";

import { OutcomeBadge } from "@/components/ui/Badge";
import { DataState, EmptyState } from "@/components/ui/DataState";
import { PageHeader } from "@/components/ui/PageHeader";
import { Panel } from "@/components/ui/Panel";
import { SkeletonRows } from "@/components/ui/Skeleton";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/Table";
import { formatSeconds, modeLabel } from "@/lib/format";
import { useIncidents } from "@/lib/hooks";

export function IncidentsPage() {
  const incidents = useIncidents();
  return (
    <>
      <PageHeader title="Incidents" description="Every time the guardian saw a breach, whether or not it ended in a rollback." />
      <Panel title="All incidents">
        <DataState
          query={incidents}
          skeleton={<SkeletonRows rows={5} label="Loading incidents" />}
          isEmpty={(d) => d.length === 0}
          empty={<EmptyState title="No incidents yet" body="Incidents appear when a scenario run causes a breach. Run the hard fault scenario to create one." action={<Link to="/lab">Go to scenarios</Link>} />}
        >
          {(list) => (
            <Table caption="Incidents and how they ended">
              <THead>
                <TR>
                  <TH>Incident</TH>
                  <TH>Outcome</TH>
                  <TH>Rolled back</TH>
                  <TH className="text-right">Opened at</TH>
                  <TH className="text-right">Lasted</TH>
                </TR>
              </THead>
              <TBody>
                {list.map((i) => (
                  <TR key={`${i.run_id}-${i.number}`}>
                    <TD head>
                      <Link to={`/runs/${i.run_id}`} aria-label={`${i.title}, incident ${i.number}, run ${i.run_id}`} className="text-ink">
                        {i.title}, incident {i.number}
                      </Link>{" "}
                      <span className="num font-outlier text-muted">run {i.run_id}{i.mode === "live" && `, ${modeLabel(i)}`}</span>
                    </TD>
                    <TD label="Outcome">
                      <OutcomeBadge outcome={i.outcome} />
                    </TD>
                    <TD label="Rolled back" className="text-ink-2">{i.rolled_back ? "Yes" : "No"}</TD>
                    <TD label="Opened at" className="num text-right font-outlier">{formatSeconds(i.opened_t_s)}</TD>
                    <TD label="Lasted" className="num text-right font-outlier">{i.closed_t_s === null ? "open" : formatSeconds(i.closed_t_s - i.opened_t_s)}</TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          )}
        </DataState>
      </Panel>
    </>
  );
}
