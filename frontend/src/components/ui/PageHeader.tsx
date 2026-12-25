import { useEffect, type ReactNode } from "react";

interface Props {
  title: string;
  description?: string;
  actions?: ReactNode;
}

/** Names the page: in its heading, in the browser tab, and as what a screen reader says on arriving. */
export function PageHeader({ title, description, actions }: Props) {
  useEffect(() => {
    document.title = `${title}, Deployment Guardian`;
  }, [title]);
  return (
    <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3 pb-5">
      <div className="min-w-0">
        <h1 id="page-title">{title}</h1>
        {description && <p className="mt-1.5 max-w-[60ch] text-ink-2">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}
