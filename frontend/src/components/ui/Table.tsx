import type { ReactNode, TdHTMLAttributes, ThHTMLAttributes } from "react";

import { cn } from "@/lib/cn";

interface TableProps {
  children: ReactNode;
  caption: string;
  /** On phones, turn each row into a labelled block. Switch it off for long numeric tables, which scroll sideways instead. */
  stack?: boolean;
}

/** Tables, not cards: horizontal rules only, sentence-case heads. Give each TD a `label` so a stacked row can name it. */
export function Table({ children, caption, stack = true }: TableProps) {
  return (
    <div className={cn("overflow-x-auto", stack && "max-sm:overflow-visible")}>
      <table
        data-stack={stack || undefined}
        className={cn(
          "w-full border-collapse text-left text-sm",
          stack
            ? "max-sm:block sm:min-w-[40rem] max-sm:[&_tbody]:block max-sm:[&_thead]:sr-only max-sm:[&_tbody_tr]:block max-sm:[&_tbody_tr]:border-b max-sm:[&_tbody_tr]:border-rule max-sm:[&_tbody_tr]:py-3 max-sm:[&_tbody_tr:first-child]:pt-0 max-sm:[&_tbody_tr:last-child]:border-0 max-sm:[&_tbody_tr:last-child]:pb-0"
            : "min-w-[40rem] [&_td]:whitespace-nowrap",
        )}
      >
        <caption className="visually-hidden">{caption}</caption>
        {children}
      </table>
    </div>
  );
}

export const TH = ({ className, ...p }: ThHTMLAttributes<HTMLTableCellElement>) => (
  <th scope="col" className={cn("border-b border-rule-2 py-2 pr-4 font-medium whitespace-nowrap text-muted", className)} {...p} />
);

export const TD = ({ className, label, ...p }: TdHTMLAttributes<HTMLTableCellElement> & { label?: string }) => (
  <td
    data-label={label}
    className={cn(
      "border-b border-rule py-2.5 pr-4 align-middle",
      "max-sm:in-data-stack:border-0 max-sm:in-data-stack:py-1 max-sm:in-data-stack:pr-0",
      label
        ? "max-sm:in-data-stack:flex max-sm:in-data-stack:items-baseline max-sm:in-data-stack:justify-between max-sm:in-data-stack:gap-4 max-sm:in-data-stack:text-right max-sm:in-data-stack:before:shrink-0 max-sm:in-data-stack:before:font-body max-sm:in-data-stack:before:text-muted max-sm:in-data-stack:before:content-[attr(data-label)]"
        : "max-sm:in-data-stack:block max-sm:in-data-stack:text-left",
      className,
    )}
    {...p}
  />
);
