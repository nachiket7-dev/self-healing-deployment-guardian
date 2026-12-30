import { Badge } from "@/components/ui/Badge";
import { cn } from "@/lib/cn";
import { clock, type Entry, type Fact, type Reply } from "@/lib/release";

/** One thing that was said. An answer that only this visitor sees has no time of its own. */
export type Said = Reply & Partial<Pick<Entry, "at_s" | "basis" | "pending">>;

const DOT: Partial<Record<Entry["kind"], string>> = { warning: "bg-accent", ask: "bg-accent", suggestion: "bg-accent", bad: "bg-bad", good: "bg-ok", switch: "bg-cool" };
/** How far an explanation can be trusted, decided by code and never by the AI. */
const BASIS: Record<NonNullable<Entry["basis"]>, string> = {
  direct: "Direct evidence",
  indirect: "Indirect evidence",
  not_sure: "Not sure",
  reading: "Its reading of the record",
  guess: "A guess",
};
const LINE: Record<string, string> = { "+": "bg-ok-soft text-ok", "-": "bg-bad-soft text-bad" };

/** One recorded thing: lines of code, what was measured, or an error in the app's own words. */
function Evidence({ fact }: { fact: Fact }) {
  const marked = fact.kind === "change" || fact.kind === "edit"; // other code can begin with a minus of its own
  return (
    <li className="min-w-0">
      <p className="text-sm break-words text-ink-2">{fact.title}</p>
      {fact.lines.length > 0 && (
        <ul className="m-0 mt-1 list-none space-y-px p-0">
          {fact.lines.map((line, i) => (
            <li key={i} className={cn("num px-2 py-0.5 font-outlier text-xs break-words whitespace-pre-wrap", (marked && LINE[line[0]]) || "text-ink-2")}>
              {line}
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}

/** Code that the helper suggests. The reader has to know that it was only written, not tried. */
function Edits({ edits }: { edits: Fact[] }) {
  return (
    <div data-part="edits" className="mt-2">
      <ul className="m-0 list-none space-y-3 p-0">{edits.map((f) => <Evidence key={f.key} fact={f} />)}</ul>
      <p className="mt-2 max-w-[65ch] text-sm text-muted">Nobody has tried this change, and the guardian will not use it. Test it in your own copy first.</p>
    </div>
  );
}

/**
 * Everything that was said about a release, in order. The guardian writes from fixed rules. The helper is an AI, and is
 * told apart by its name and a dashed line. What a sentence rests on opens under it.
 */
export function Thread({ entries, facts, you = "You" }: { entries: Said[]; facts: Record<string, Fact>; /** Who the person in it is, for whoever reads it. */ you?: string }) {
  const names: Record<Entry["who"], string> = { guardian: "Guardian", helper: "Helper, an AI", you };
  return (
    <ol className="m-0 list-none p-0">
      {entries.map((e, i) => {
        const shown = e.facts.flatMap((k) => (facts[k] ? [facts[k]] : []));
        return (
          <li key={i} data-part="entry" data-who={e.who} className={cn("relative border-l pb-5 pl-5 last:pb-0", e.who === "helper" ? "border-dashed border-field" : "border-rule-2")}>
            <span aria-hidden="true" className={cn("absolute top-2 -left-[4.5px] size-2 rounded-full", DOT[e.kind] ?? "bg-muted", e.pending && "animate-pulse")} />
            <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-muted">
              <span className="font-medium text-ink-2">{names[e.who]}</span>
              {e.at_s !== undefined && <span className="num font-outlier">{clock(e.at_s)}</span>}
              {e.basis && <Badge>{BASIS[e.basis]}</Badge>}
            </p>
            <p className={cn("mt-0.5 max-w-[65ch] break-words", e.pending || e.kind === "quiet" ? "text-ink-2" : "text-ink")}>
              {e.text}
              {e.pending && <span className="visually-hidden"> Under way.</span>}
            </p>
            {!!e.edits?.length && <Edits edits={e.edits} />}
            {shown.length > 0 && (
              <details className="mt-1">
                <summary className="inline-flex cursor-pointer items-center text-sm text-ink-2 underline underline-offset-4 pointer-coarse:h-11">
                  What this rests on<span className="visually-hidden">: {e.text.slice(0, 40)}</span>
                </summary>
                <ul className="m-0 mt-2 list-none space-y-3 p-0">{shown.map((f) => <Evidence key={f.key} fact={f} />)}</ul>
              </details>
            )}
          </li>
        );
      })}
    </ol>
  );
}
