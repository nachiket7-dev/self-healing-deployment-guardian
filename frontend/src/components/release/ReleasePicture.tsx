import { Measured, TrafficPicture, dotGap, type Side, type Tone } from "@/components/charts/Topology";
import { formatMs } from "@/lib/format";
import { describeCheck, isGoing, versionOf, type Release, type Role } from "@/lib/release";

/** How the version that visitors get is doing. An unresolved end stays red, however good one check looks. */
function health(r: Release, role: Role): { tone: Tone; word: string } {
  const w = r.windows.at(-1);
  if (r.outcome === "needs_person") return { tone: "bad", word: "Needs a person" };
  if (r.outcome === "taken_back") return { tone: "ok", word: "Serving, checked" };
  if (r.outcome === "kept") return { tone: "ok", word: "Serving, kept" };
  if (!w || w.serving !== role) return { tone: "cool", word: "Serving" }; // no check since the switch
  if (w.judged && w.verdict === "breach") return { tone: "bad", word: "Failing" };
  return { tone: "cool", word: w.judged ? "Serving, healthy" : "Serving" };
}

function standby(r: Release, role: Role): string {
  if (role === "v1") return isGoing(r) ? "Ready to take over" : "No visitors";
  if (r.phase === "starting") return "Not started yet";
  if (r.phase === "deploying") return "Starting";
  if (r.phase === "learning") return "Ready, no visitors";
  return r.outcome === "never_served" ? "Never served" : "No visitors";
}

/** Where visitors go, and what the same test requests gave from both versions in the last check. */
export function ReleasePicture({ release: r, moving = true }: { release: Release; /** False while a recording is paused. */ moving?: boolean }) {
  const w = r.windows.at(-1);
  const testing = isGoing(r) && ["learning", "watching", "deciding", "recovering"].includes(r.phase);
  const asked = w?.sides.v1.requests ?? 0;
  const both = !!w && w.sides.v2.requests > 0; // while it learns, only the old version is asked
  const side = (role: Role): Side => {
    const serving = r.serving === versionOf(r, role);
    const now = serving ? health(r, role) : { tone: "muted" as const, word: standby(r, role) };
    const s = w?.sides[role];
    const lines = s && s.requests > 0 ? [<>failed <Measured>{s.errors}</Measured> of <Measured>{s.requests}</Measured></>, <>p95 <Measured>{formatMs(s.p95_ms)}</Measured></>] : [];
    return { title: versionOf(r, role), ...now, lines, serving, gap: testing && s && s.requests > 0 ? dotGap(s.requests, asked) : null };
  };
  const [v1, v2] = [side("v1"), side("v2")];
  return (
    <TrafficPicture
      source={{ title: "Requests", lines: w ? [<Measured strong={false}>{asked}</Measured>, both ? "to each" : `to ${r.from_version}`] : [isGoing(r) ? "none yet" : "none"] }}
      router={["visitors to", <Measured strong={false}>{r.serving}</Measured>]}
      sides={{ v1, v2 }}
      into={w ? { tone: (v1.serving ? v1 : v2).tone, gap: testing ? dotGap(asked, asked) : null } : null}
      moving={testing && moving}
    >
      {describeCheck(r, w)}
    </TrafficPicture>
  );
}
