import { useLayoutEffect, useRef, useState, type HTMLAttributes, type ReactNode, type TdHTMLAttributes, type ThHTMLAttributes } from "react";

import { cn } from "@/lib/cn";

interface TableProps {
  children: ReactNode;
  caption: string;
  /** On phones, turn each row into a labelled block. Switch it off for long numeric tables, which scroll sideways instead. */
  stack?: boolean;
}

/**
 * Tables, not cards: horizontal rules only, sentence-case heads. Give each TD a `label` so a stacked row can name it,
 * and mark the one that names the row with `head`. The roles are written out because a browser may forget them once
 * a phone lays the table out as blocks.
 */
export function Table({ children, caption, stack = true }: TableProps) {
  const box = useRef<HTMLDivElement>(null);
  const [scrolls, setScrolls] = useState(false);
  useLayoutEffect(() => {
    const el = box.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => setScrolls(el.scrollWidth > el.clientWidth + 1));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  return (
    <div
      ref={box}
      {...(scrolls && { role: "region", "aria-label": caption, tabIndex: 0 })}
      className={cn("-mx-1 overflow-x-auto px-1", stack && "max-sm:overflow-visible")}
    >
      <table
        role="table"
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

export const THead = (p: HTMLAttributes<HTMLTableSectionElement>) => <thead role="rowgroup" {...p} />;
export const TBody = (p: HTMLAttributes<HTMLTableSectionElement>) => <tbody role="rowgroup" {...p} />;
export const TR = (p: HTMLAttributes<HTMLTableRowElement>) => <tr role="row" {...p} />;

export const TH = ({ className, ...p }: ThHTMLAttributes<HTMLTableCellElement>) => (
  <th scope="col" role="columnheader" className={cn("border-b border-rule-2 py-2 pr-4 font-medium whitespace-nowrap text-muted", className)} {...p} />
);

interface CellProps extends TdHTMLAttributes<HTMLTableCellElement> {
  label?: string;
  /** This cell names the row, so a screen reader says it with every other cell. */
  head?: boolean;
}

export const TD = ({ className, label, head, ...p }: CellProps) => {
  const cell = {
    "data-label": label,
    className: cn(
      "border-b border-rule py-2.5 pr-4 align-middle",
      head && "text-left font-normal",
      "max-sm:in-data-stack:border-0 max-sm:in-data-stack:py-1 max-sm:in-data-stack:pr-0",
      label
        ? "max-sm:in-data-stack:flex max-sm:in-data-stack:items-baseline max-sm:in-data-stack:justify-between max-sm:in-data-stack:gap-4 max-sm:in-data-stack:text-right max-sm:in-data-stack:before:shrink-0 max-sm:in-data-stack:before:font-body max-sm:in-data-stack:before:text-muted max-sm:in-data-stack:before:content-[attr(data-label)]"
        : "max-sm:in-data-stack:block max-sm:in-data-stack:text-left",
      className,
    ),
    ...p,
  };
  return head ? <th scope="row" role="rowheader" {...cell} /> : <td role="cell" {...cell} />;
};
