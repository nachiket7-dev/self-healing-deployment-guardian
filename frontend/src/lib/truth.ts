import sheet from "../../../apps/bookshop/truth.json";

import type { Fact, Release } from "./release";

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
  /** Only what it blames can be judged by code. Its words are for the reader to compare. */
  helper: Judged | null;
}

/** How many explanations were right the two times that the helper was measured, in trials/helper. A test compares it with the marks there. */
export const MEASURED = { before: { right: 20, of: 40 }, repaired: { right: 34, of: 40 } };

/** A release from before the repair does not say whom the helper blamed. The first page and the list of past releases still have some. */
function measured(r: Release): string {
  const { before, repaired } = MEASURED;
  const test = (m: typeof before) => `In a test with ${m.of} other releases, ${m.right} of its explanations were right.`;
  return r.blamed ? test(repaired) : `${test(before)} Since its repair, ${repaired.right} of ${repaired.of} are.`;
}

const DID: Partial<Record<NonNullable<Release["outcome"]>, string>> = {
  taken_back: "Took it back.",
  never_served: "Sent no visitor to it.",
  kept: "Called it good.",
  good: "Called it good.",
};

const fileOf = (change?: Fact) => change?.title.split(":")[0];

/** Who was blamed: a file, or null for nothing. Undefined if nobody could say, or if an older guardian did not record it. */
function judge(blamed: string | null | undefined, truth: Truth): Judged {
  if (blamed === undefined) return { text: "Were not sure.", right: null };
  return { text: blamed ? `Named ${blamed}.` : "Blamed nothing.", right: blamed === truth.file };
}

/** What the helper said. Code can only judge whom it blamed, so its words are left to the reader. */
function helped(r: Release, truth: Truth): Judged | null {
  const said = r.thread.find((e) => e.who === "helper" && !e.pending && e.kind !== "answer");
  if (!said) return null;
  if (!said.basis) return { text: "Had no explanation this time.", right: null };
  const blamed = r.blamed === "none" ? null : fileOf(r.facts[r.blamed ?? ""]);
  if (said.basis === "not_sure" || blamed === undefined) {
    const how = said.basis === "not_sure" ? "Was not sure what is to blame." : "Explained it in its own words.";
    return { text: `${how} Compare that with this. ${measured(r)}`, right: null };
  }
  return { text: `${judge(blamed, truth).text} Compare its words with this. ${measured(r)}`, right: blamed === truth.file };
}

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
  const named = found && found.basis !== "not_sure" ? fileOf(found.facts.map((k) => r.facts[k]).find((f) => f?.kind === "change")) : undefined;
  return {
    truth: truth.text,
    guardian: did ? { text: did, right: (truth.ends === "good") === (did === DID.good) } : { text: "This release has no result, so there is nothing to compare.", right: null },
    rules: found ? judge(named, truth) : { text: "Blamed nothing.", right: did ? truth.file === null : null },
    helper: helped(r, truth),
  };
}
