import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/Button";
import { clock, type Offer, type Release } from "@/lib/release";

interface KeyFieldProps {
  value: string;
  onChange: (key: string) => void;
  error?: string;
}

/** The owner's key. It stays in this tab's memory: it is never put in the address, in storage or on the screen. */
export function KeyField({ value, onChange, error }: KeyFieldProps) {
  return (
    <div>
      <label htmlFor="field-key" className="block text-ink">
        Your key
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
        {error ?? "Only the owner can start or keep a release for now. Anyone can watch one."}
      </p>
    </div>
  );
}

interface StartProps {
  offers: Offer[];
  busy: boolean;
  keyField: Omit<KeyFieldProps, "error">;
  /** What went wrong with the last try, and whether it was the key. */
  error?: { text: string; key: boolean };
  onStart: (version: string) => void;
}

/** Choose a release, read what will happen, and agree to all of it once. */
export function StartRelease({ offers, busy, keyField, error, onStart }: StartProps) {
  const [chosen, setChosen] = useState(offers[0].version);
  const offer = offers.find((o) => o.version === chosen)!;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!busy) onStart(chosen);
  };
  return (
    <form onSubmit={submit} className="grid gap-x-10 gap-y-6 lg:grid-cols-2">
      <fieldset className="m-0 min-w-0 border-0 p-0">
        <legend className="mb-2 p-0 font-medium">Choose a release</legend>
        <div className="divide-y divide-rule">
          {offers.map((o) => (
            <label key={o.version} className="flex cursor-pointer gap-3 py-3">
              <input type="radio" name="release" value={o.version} checked={o.version === chosen} onChange={() => setChosen(o.version)} aria-describedby={`changes-${o.version}`} className="mt-1 size-4 shrink-0 accent-accent" />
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
        <ol className="m-0 max-w-[65ch] list-decimal space-y-2 pl-5 text-ink-2">
          {offer.plan.map((step) => <li key={step}>{step}</li>)}
        </ol>
        <div className="mt-6">
          <KeyField {...keyField} error={error?.key ? error.text : undefined} />
        </div>
        {error && !error.key && <p role="alert" className="mt-4 text-sm text-bad">{error.text}</p>}
        <Button type="submit" variant="primary" busy={busy} className="mt-4">
          {busy ? "Starting" : `Start release ${chosen}`}
        </Button>
      </div>
    </form>
  );
}

interface KeepProps {
  release: Pick<Release, "version" | "from_version" | "question">;
  busy: boolean;
  error?: string;
  onAnswer: (keep: boolean) => void;
  /** The key field, if the page does not know the key yet. */
  children?: React.ReactNode;
}

/** The answer to "keep it, or not?", the one thing in a release that the guardian leaves to a person. */
export function KeepQuestion({ release: r, busy, error, onAnswer, children }: KeepProps) {
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (!busy) onAnswer(true);
      }}
      className="mb-6 space-y-4"
    >
      {children}
      <div role="group" aria-label={`Keep ${r.version}, or not?`} className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <Button type="submit" variant="primary" busy={busy}>Keep {r.version}</Button>
        <Button busy={busy} onClick={() => onAnswer(false)}>Go back to {r.from_version}</Button>
      </div>
      <p role={error ? "alert" : undefined} className={error ? "text-sm text-bad" : "text-sm text-muted"}>
        {error ?? <>Without an answer, visitors go back to <span className="num">{r.from_version}</span> in <span className="num font-outlier">{clock(r.question?.left_s ?? 0)}</span>.</>}
      </p>
    </form>
  );
}

interface AskProps {
  going: boolean;
  /** The helper is still writing. */
  busy: boolean;
  error?: string;
  /** Questions to try with one press. */
  suggested: string[];
  onAsk: (text: string) => void;
  /** Shown when the page does not know the key yet, for example after a reload. */
  children?: React.ReactNode;
}

/** Questions only. Nothing typed here can start, stop or switch anything. */
export function AskBox({ going, busy, error, suggested, onAsk, children }: AskProps) {
  const [text, setText] = useState("");
  const send = (question: string) => {
    if (busy || !question.trim()) return;
    onAsk(question.trim());
    setText("");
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
          Ask about this release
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
          {error ?? (going ? "While the release is going, the guardian answers from the record. The AI joins afterwards." : "The helper is a small free AI. It explains and never acts, and it can be wrong.")}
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
