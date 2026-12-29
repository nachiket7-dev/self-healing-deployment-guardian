import { useState, type FormEvent, type ReactNode } from "react";

import { Button } from "@/components/ui/Button";
import { formatOwnTime } from "@/lib/format";
import { clock, type Limits, type Offer, type Release, type Suggestion } from "@/lib/release";

interface KeyFieldProps {
  value: string;
  onChange: (key: string) => void;
  error?: string;
}

/** The owner's key, asked for only where a limit is reached. It is never put in the address, in storage or on the screen. */
export function KeyField({ value, onChange, error }: KeyFieldProps) {
  return (
    <div>
      <label htmlFor="field-key" className="block text-ink">
        The owner’s key
      </label>
      <input
        id="field-key"
        name="key"
        type="password"
        autoComplete="current-password"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        aria-invalid={error ? true : undefined}
        aria-describedby="note-key"
        className="mt-1.5 h-9 w-full max-w-80 rounded-pill border border-field bg-paper px-2.5 text-ink aria-invalid:border-bad pointer-coarse:h-11"
      />
      <p id="note-key" role={error ? "alert" : undefined} className={error ? "mt-1.5 text-sm text-bad" : "mt-1.5 text-sm text-muted"}>
        {error ?? "The owner of this guardian has no limits."}
      </p>
    </div>
  );
}

interface StartProps {
  offers: Offer[];
  /** The version to begin with, for example the one whose recording was just on the page. After 1.2a that is 1.2. */
  first?: string;
  limits: Limits;
  busy: boolean;
  error?: string;
  onStart: (version: string) => void;
  /** The key field, once a limit is reached. */
  children?: ReactNode;
}

/** Choose a release, read what will happen, and agree to all of it once. */
export function StartRelease({ offers, first, limits, busy, error, onStart, children }: StartProps) {
  const [chosen, setChosen] = useState(first);
  const offer = offers.find((o) => o.version === chosen) ?? offers.find((o) => chosen?.startsWith(o.version)) ?? offers[0];
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!busy) onStart(offer.version);
  };
  const { left, releases, next_at } = limits;
  return (
    <form onSubmit={submit} className="grid gap-x-10 gap-y-6 lg:grid-cols-2">
      <fieldset className="m-0 min-w-0 border-0 p-0">
        <legend className="mb-1 p-0 font-medium">Choose a release</legend>
        <p className="max-w-[65ch] text-sm text-muted">Some of them are broken on purpose. The guardian and the helper are not told which.</p>
        <div className="mt-1 divide-y divide-rule">
          {offers.map((o) => (
            <label key={o.version} className="flex cursor-pointer gap-3 py-3">
              <input type="radio" name="release" value={o.version} checked={o.version === offer.version} onChange={() => setChosen(o.version)} aria-describedby={`changes-${o.version}`} className="mt-1 size-4 shrink-0 accent-accent" />
              <span className="min-w-0">
                <span className="text-ink">
                  <span className="num">{o.version}</span>, {o.title.toLowerCase()}
                </span>
                <span id={`changes-${o.version}`} className="mt-1 block space-y-0.5 text-sm text-ink-2">
                  {o.changes.map((c) => (
                    <span key={c.file} className="block">{c.text}.</span>
                  ))}
                </span>
              </span>
            </label>
          ))}
        </div>
      </fieldset>
      <div className="min-w-0">
        <h3 className="mb-2">What will happen</h3>
        <Plan steps={offer.plan} />
        <p className="mt-6 max-w-[65ch] text-sm text-ink-2">
          {left > 0 ? (
            <><span className="num font-outlier">{left}</span> of today’s <span className="num font-outlier">{releases}</span> releases are left. Everybody shares them, because the servers are free ones.</>
          ) : (
            <>Today’s <span className="num font-outlier">{releases}</span> releases are used up.{next_at && <> The next one can start on <span className="num font-outlier">{formatOwnTime(next_at)}</span>.</>} The recorded ones can always be watched.</>
          )}
        </p>
        {error && <p role="alert" className="mt-4 max-w-[65ch] text-sm text-bad">{error}</p>}
        {children && <div className="mt-4">{children}</div>}
        <Button type="submit" variant="primary" busy={busy} className="mt-4">
          {busy ? "Starting" : `Start release ${offer.version}`}
        </Button>
      </div>
    </form>
  );
}

const Plan = ({ steps }: { steps: string[] }) => (
  <ol className="m-0 max-w-[65ch] list-decimal space-y-2 pl-5 text-ink-2">
    {steps.map((step) => <li key={step}>{step}</li>)}
  </ol>
);

interface KeepProps {
  release: Pick<Release, "version" | "from_version" | "question">;
  busy: boolean;
  error?: string;
  onAnswer: (keep: boolean) => void;
}

/** The answer to "keep it, or not?", the one thing in a release that the guardian leaves to a person: the one who started it. */
export function KeepQuestion({ release: r, busy, error, onAnswer }: KeepProps) {
  return (
    <div className="mb-6 space-y-4">
      <div role="group" aria-label={`Keep ${r.version}, or not?`} className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <Button variant="primary" busy={busy} onClick={() => onAnswer(true)}>Keep {r.version}</Button>
        <Button busy={busy} onClick={() => onAnswer(false)}>Go back to {r.from_version}</Button>
      </div>
      <p role={error ? "alert" : undefined} className={error ? "text-sm text-bad" : "text-sm text-muted"}>
        {error ?? <WithoutAnswer release={r} />}
      </p>
    </div>
  );
}

export const WithoutAnswer = ({ release: r }: Pick<KeepProps, "release">) => (
  <>Without an answer, visitors go back to <span className="num">{r.from_version}</span> in <span className="num font-outlier">{clock(r.question?.left_s ?? 0)}</span>.</>
);

interface NextStepProps {
  release: Pick<Release, "version" | "from_version">;
  suggestion: Suggestion;
  busy: boolean;
  error?: string;
  onAnswer: (accept: boolean) => void;
  /** The key field, once a limit is reached. */
  children?: ReactNode;
}

/**
 * What was suggested once a release is over, for the one who started it. The step and its plan are the guardian's words,
 * also when the AI chose it, and the two buttons can do nothing else. What was suggested is the primary.
 */
export function NextStep({ release: r, suggestion: s, busy, error, onAnswer, children }: NextStepProps) {
  const staying = s.advice === "stay";
  const same = s.version === r.version;
  const step = same ? s.step : `${s.step}, as ${s.version}`;
  const buttons = [
    <Button key="yes" variant={staying ? "secondary" : "primary"} busy={busy} onClick={() => onAnswer(true)}>Release {s.version}{same && " again"}</Button>,
    <Button key="no" variant={staying ? "primary" : "secondary"} busy={busy} onClick={() => onAnswer(false)}>Stay on {r.from_version}</Button>,
  ];
  return (
    <div className="mb-6 space-y-4">
      <p className="max-w-[60ch] break-words">
        {s.who === "helper" ? "The helper, an AI, suggests" : "The guardian suggests"}
        {staying ? ` to stay on ${r.from_version}. ${s.why} You can also ${step}.` : `: ${step}. ${s.why}`}
      </p>
      <div role="group" aria-label="What to do next" className="flex flex-wrap items-center gap-x-3 gap-y-2">{staying ? buttons.reverse() : buttons}</div>
      <p role={error ? "alert" : undefined} className={error ? "text-sm text-bad" : "text-sm text-muted"}>
        {error ?? "Nothing happens until you answer, and your answer counts once."}
      </p>
      {children}
      <details>
        <summary className="inline-flex cursor-pointer items-center text-sm text-ink-2 underline underline-offset-4 pointer-coarse:h-11">What will happen if you release {s.version}</summary>
        <div className="mt-2 text-sm"><Plan steps={s.plan} /></div>
      </details>
    </div>
  );
}

interface AskProps {
  going: boolean;
  /** The answer is on its way. */
  busy: boolean;
  error?: string;
  /** Questions to try with one press. */
  suggested: string[];
  /** Fails if there was no answer. Then the question comes back into the field. */
  onAsk: (text: string) => Promise<unknown>;
  /** The key field, once a limit is reached. */
  children?: ReactNode;
}

/** Questions only. Nothing typed here can start, stop or switch anything. */
export function AskBox({ going, busy, error, suggested, onAsk, children }: AskProps) {
  const [text, setText] = useState("");
  const send = (question: string) => {
    if (busy || !question.trim()) return;
    setText("");
    onAsk(question.trim()).catch(() => setText(question)); // so that it can be sent again
  };
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        send(text);
      }}
      className="space-y-3"
    >
      <div>
        <label htmlFor="field-question" className="block text-ink">
          Your question
        </label>
        <div className="mt-1.5 flex gap-2">
          <input
            id="field-question"
            name="question"
            value={text}
            maxLength={300}
            autoComplete="off"
            onChange={(e) => setText(e.target.value)}
            aria-describedby="note-question"
            className="h-9 min-w-0 flex-1 rounded-pill border border-field bg-paper px-2.5 text-ink pointer-coarse:h-11"
          />
          <Button type="submit" busy={busy}>Ask</Button>
        </div>
        <p id="note-question" role={error ? "alert" : undefined} className={error ? "mt-1.5 text-sm text-bad" : "mt-1.5 text-sm text-muted"}>
          {error ?? (going ? "While the release is going, the guardian answers from the record. The AI joins afterwards." : "The helper is a small free AI at Cloudflare. It never acts, and it can be wrong. Only you see its answers. Leave out anything private.")}
        </p>
      </div>
      {!going && suggested.length > 0 && (
        <div role="group" aria-label="Questions to try" className="-mx-3.5 flex flex-wrap gap-1">
          {suggested.map((q) => (
            <Button key={q} variant="quiet" busy={busy} onClick={() => send(q)} className="max-w-full whitespace-normal! text-left">{q}</Button>
          ))}
        </div>
      )}
      {children}
    </form>
  );
}
