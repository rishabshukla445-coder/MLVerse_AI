import Link from "next/link";
import type { ReactNode } from "react";

export function Card({
  children,
  className = "",
  as: Tag = "section",
}: {
  children: ReactNode;
  className?: string;
  as?: "section" | "div" | "article";
}) {
  return (
    <Tag className={`rounded-xl border border-line bg-surface/75 p-5 backdrop-blur-sm ${className}`}>{children}</Tag>
  );
}

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
}) {
  return (
    <header className="mb-6 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="mt-1 max-w-2xl text-sm text-muted">{description}</p>}
      </div>
      {actions}
    </header>
  );
}

const badgeTones = {
  neutral: "border-line text-muted",
  accent: "border-accent/40 text-accent",
  ok: "border-ok/40 text-ok",
  warn: "border-warn/40 text-warn",
  danger: "border-danger/40 text-danger",
} as const;

export function Badge({
  children,
  tone = "neutral",
}: {
  children: ReactNode;
  tone?: keyof typeof badgeTones;
}) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-medium ${badgeTones[tone]}`}
    >
      {children}
    </span>
  );
}

const buttonBase =
  "inline-flex items-center justify-center rounded-lg px-3.5 py-2 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50";
const buttonTones = {
  primary: "bg-accent-strong text-white hover:bg-accent",
  secondary: "border border-line bg-surface-2 text-fg hover:border-accent/60",
} as const;

export function ButtonLink({
  href,
  children,
  tone = "primary",
}: {
  href: string;
  children: ReactNode;
  tone?: keyof typeof buttonTones;
}) {
  return (
    <Link href={href} className={`${buttonBase} ${buttonTones[tone]}`}>
      {children}
    </Link>
  );
}

export function Button({
  children,
  onClick,
  tone = "secondary",
  disabled,
}: {
  children: ReactNode;
  onClick?: () => void;
  tone?: keyof typeof buttonTones;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className={`${buttonBase} ${buttonTones[tone]}`}
    >
      {children}
    </button>
  );
}

export function LoadingState({ label = "Loading" }: { label?: string }) {
  return (
    <div role="status" aria-live="polite" className="animate-pulse space-y-3">
      <span className="sr-only">{label}…</span>
      <div className="h-4 w-1/3 rounded bg-surface-2" />
      <div className="h-4 w-2/3 rounded bg-surface-2" />
      <div className="h-4 w-1/2 rounded bg-surface-2" />
    </div>
  );
}

export function ErrorState({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
  /** Accepted for compatibility. Internal IDs are never shown to users. */
  requestId?: string;
}) {
  return (
    <div role="alert" className="rounded-lg border border-danger/40 bg-danger/10 p-4 text-sm">
      <p className="font-medium text-danger">Something went wrong</p>
      <p className="mt-1 text-fg">{message}</p>
      {onRetry && (
        <div className="mt-3">
          <Button onClick={onRetry}>Try again</Button>
        </div>
      )}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="rounded-lg border border-dashed border-line p-6 text-center">
      <p className="font-medium">{title}</p>
      <p className="mx-auto mt-1 max-w-md text-sm text-muted">{description}</p>
      {action && <div className="mt-4 flex justify-center">{action}</div>}
    </div>
  );
}

export function ComingSoon({
  title,
  description,
  phase,
  planned,
}: {
  title: string;
  description: string;
  phase: string;
  planned: string[];
}) {
  return (
    <>
      <PageHeader title={title} description={description} actions={<Badge tone="warn">{phase}</Badge>} />
      <Card>
        <h2 className="text-sm font-semibold uppercase tracking-wide text-muted">
          Planned for this module
        </h2>
        <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm">
          {planned.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
        <p className="mt-4 text-sm text-muted">
          This module is not available yet. The learning content in{" "}
          <Link href="/learn" className="text-accent underline underline-offset-2">
            Learn
          </Link>{" "}
          is available to browse.
        </p>
      </Card>
    </>
  );
}
