import type { InputHTMLAttributes, SelectHTMLAttributes } from "react";

import { cn } from "@/lib/cn";

interface Props extends SelectHTMLAttributes<HTMLSelectElement> {
  label: string;
  options: { value: string; label: string }[];
}

export function SelectField({ label, options, id, name, ...rest }: Props) {
  const fieldId = id ?? `field-${name ?? label.toLowerCase().replace(/\s+/g, "-")}`;
  return (
    <div className="flex max-w-full items-center gap-2 text-sm text-muted">
      <label htmlFor={fieldId}>{label}</label>
      <select
        id={fieldId}
        name={name ?? fieldId}
        className="h-9 min-w-0 rounded-pill border border-field bg-paper px-2.5 text-ink pointer-coarse:h-11"
        {...rest}
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </div>
  );
}

export function NumberField({ label, id, name, ...rest }: Omit<InputHTMLAttributes<HTMLInputElement>, "type"> & { label: string }) {
  const fieldId = id ?? `field-${name ?? label.toLowerCase().replace(/\s+/g, "-")}`;
  return (
    <div className="flex items-center gap-2 text-sm text-muted">
      <label htmlFor={fieldId}>{label}</label>
      <input
        id={fieldId}
        name={name ?? fieldId}
        type="number"
        inputMode="numeric"
        className="num h-9 w-20 rounded-pill border border-field bg-paper px-2.5 font-outlier text-ink aria-invalid:border-bad pointer-coarse:h-11"
        {...rest}
      />
    </div>
  );
}

interface SettingProps extends Omit<InputHTMLAttributes<HTMLInputElement>, "type" | "id"> {
  label: string;
  name: string;
  /** What the setting does, in a sentence. */
  note: string;
  unit?: string;
  defaultText: string;
  /** Replaces the note while the value is refused. */
  error?: string;
}

/** A number to choose, with its default beside it and what it changes underneath. */
export function SettingField({ label, name, note, unit, defaultText, error, ...rest }: SettingProps) {
  return (
    <div>
      <label htmlFor={`field-${name}`} className="block text-ink">
        {label}
      </label>
      <div className="mt-1.5 flex items-center gap-2 text-sm text-muted">
        <input
          id={`field-${name}`}
          name={name}
          type="number"
          inputMode="decimal"
          aria-invalid={error ? true : undefined}
          aria-describedby={`note-${name}`}
          className="num h-9 w-20 rounded-pill border border-field bg-paper px-2.5 font-outlier text-ink aria-invalid:border-bad pointer-coarse:h-11"
          {...rest}
        />
        {unit}
        <span className="ml-1">
          default <span className="num font-outlier">{defaultText}</span>
        </span>
      </div>
      <p id={`note-${name}`} role={error ? "alert" : undefined} className={cn("mt-1.5 text-sm", error ? "text-bad" : "text-muted")}>
        {error ?? note}
      </p>
    </div>
  );
}
