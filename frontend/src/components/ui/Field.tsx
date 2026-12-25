import type { InputHTMLAttributes, SelectHTMLAttributes } from "react";

interface Props extends SelectHTMLAttributes<HTMLSelectElement> {
  label: string;
  options: { value: string; label: string }[];
}

export function SelectField({ label, options, id, name, ...rest }: Props) {
  const fieldId = id ?? `field-${name ?? label.toLowerCase().replace(/\s+/g, "-")}`;
  return (
    <label htmlFor={fieldId} className="flex items-center gap-2 text-sm text-muted">
      {label}
      <select
        id={fieldId}
        name={name ?? fieldId}
        className="h-9 rounded-pill border border-rule-2 bg-paper px-2.5 text-ink pointer-coarse:h-11"
        {...rest}
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  );
}

export function NumberField({ label, id, name, ...rest }: Omit<InputHTMLAttributes<HTMLInputElement>, "type"> & { label: string }) {
  const fieldId = id ?? `field-${name ?? label.toLowerCase().replace(/\s+/g, "-")}`;
  return (
    <label htmlFor={fieldId} className="flex items-center gap-2 text-sm text-muted">
      {label}
      <input
        id={fieldId}
        name={name ?? fieldId}
        type="number"
        inputMode="numeric"
        className="num h-9 w-20 rounded-pill border border-rule-2 bg-paper px-2.5 font-outlier text-ink aria-invalid:border-bad pointer-coarse:h-11"
        {...rest}
      />
    </label>
  );
}
