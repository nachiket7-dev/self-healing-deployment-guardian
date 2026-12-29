import sheet from "../../../apps/bookshop/truth.json";

import type { Release } from "./release";

interface Truth {
  ends: string;
  /** The changed file that broke it, if one did. */
  file: string | null;
  text: string;
}

/** What somebody did about a release, and whether that was right. Null where there is nothing to say yes or no to. */
interface Judged {
  text: string;
  right: boolean | null;
}

export interface Compared {
  truth: string;
  guardian: Judged;
  rules: Judged;
  /** Its words are for the reader to compare, because no code can tell whether an explanation is true. */
  helper: string | null;
}

/** How many explanations were right when the helper was measured, in trials/helper. A test compares it with the marks there. */
export const MEASURED = { right: 20, of: 40 };

const DID: Partial<Record<NonNullable<Release["outcome"]>, string>> = {
  taken_back: "Took it back.",
  never_served: "Sent no visitor to it.",
  kept: "Called it good.",
  good: "Called it good.",
};

/** A version without one change is as good or bad as its release, unless the change that was left out is the one that broke it. */
function truthOf({ version, without }: Release): Truth | undefined {
  const truth = (sheet as Record<string, Truth>)[without?.version ?? version];
  if (!without || !truth || truth.file !== without.file) return truth;
  return { ends: "good", file: null, text: `Nothing was wrong with it. The change in ${without.file} is what broke ${without.version}, and this version does not have it.` };
}

/**
 * What was really wrong with a release that is over, beside what was said about it. The answers are in a file that the
 * guardian and the helper never see (a test checks that), and this page looks into it only at the end.
 */
export function compare(r: Release): Compared | null {
  const truth = truthOf(r);
  if (r.phase !== "ended" || !truth) return null;
  const did = r.outcome && DID[r.outcome];
  const found = r.thread.find((e) => e.kind === "finding");
  const named = found && found.basis !== "not_sure" ? found.facts.map((k) => r.facts[k]).find((f) => f?.kind === "change")?.title.split(":")[0] : undefined;
  const explained = r.thread.find((e) => e.who === "helper" && !e.pending && e.basis);
  return {
    truth: truth.text,
    guardian: did ? { text: did, right: (truth.ends === "good") === (did === DID.good) } : { text: "This release has no result, so there is nothing to compare.", right: null },
    rules: named ? { text: `Named ${named}.`, right: named === truth.file } : found ? { text: "Were not sure.", right: null } : { text: "Blamed nothing.", right: did ? truth.file === null : null },
    helper: explained ? `Explained it in its own words. Compare them with this. In a test with ${MEASURED.of} other releases, ${MEASURED.right} of its explanations were right.` : found ? "Had no explanation this time." : null,
  };
}
