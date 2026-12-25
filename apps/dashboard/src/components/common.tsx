"use client";

import { ExternalLink } from "lucide-react";
import Link from "next/link";
import { cn } from "cn";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { Loaded, Page } from "@/lib/api";
import { safeHref } from "@/lib/format";

export function PageHeader(props: {
  title: string;
  description?: React.ReactNode;
  back?: { href: string; label: string };
  children?: React.ReactNode;
}) {
  return (
    <header className="mb-6 flex flex-wrap items-start justify-between gap-4">
      <div className="min-w-0">
        {props.back && (
          <Link
            href={props.back.href}
            className="mb-1 inline-block text-muted-foreground hover:text-foreground"
          >
            ← {props.back.label}
          </Link>
        )}
        <h1 className="text-xl font-semibold tracking-tight text-balance">{props.title}</h1>
        {props.description && (
          <div className="mt-1 max-w-prose text-muted-foreground">{props.description}</div>
        )}
      </div>
      {props.children && <div className="flex flex-wrap gap-2">{props.children}</div>}
    </header>
  );
}

export function Section(props: {
  title: string;
  description?: string;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <section className={cn("mb-8", props.className)}>
      <h2 className="mb-1 font-medium">{props.title}</h2>
      {props.description && <p className="mb-3 text-muted-foreground">{props.description}</p>}
      <div className="mt-3">{props.children}</div>
    </section>
  );
}

/** Shows loading, error, or the content once there is data. */
export function Async<T>({
  state,
  children,
}: {
  state: Loaded<T>;
  children: (data: T) => React.ReactNode;
}) {
  if (state.error) {
    return (
      <Alert variant="destructive">
        <AlertTitle>Could not load this</AlertTitle>
        <AlertDescription>
          <p>{state.error}</p>
          <Button variant="outline" size="sm" className="mt-2" onClick={state.reload}>
            Try again
          </Button>
        </AlertDescription>
      </Alert>
    );
  }
  if (state.data === undefined) {
    return (
      <div role="status" aria-label="Loading" className="space-y-2">
        {[1, 2, 3, 4].map((row) => (
          <Skeleton key={row} className="h-9 w-full" />
        ))}
      </div>
    );
  }
  return (
    <div aria-busy={state.loading} className={cn(state.loading && "opacity-60")}>
      {children(state.data)}
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed px-6 py-10 text-center">
      <p className="font-medium">{title}</p>
      {children && <div className="mx-auto mt-1 max-w-md text-muted-foreground">{children}</div>}
    </div>
  );
}

export function Code({ children }: { children: React.ReactNode }) {
  return <code className="rounded bg-muted px-1.5 py-0.5 font-mono text-xs">{children}</code>;
}

export function Pager({ page, onChange }: { page: Page<unknown>; onChange: (o: number) => void }) {
  if (page.total <= page.limit && page.offset === 0) return null;
  const last = Math.min(page.offset + page.limit, page.total);
  return (
    <div className="mt-3 flex items-center justify-end gap-3 text-muted-foreground">
      <span className="tabular-nums">
        {page.items.length ? page.offset + 1 : 0}–{last} of {page.total}
      </span>
      <Button
        variant="outline"
        size="sm"
        disabled={page.offset === 0}
        onClick={() => onChange(Math.max(0, page.offset - page.limit))}
      >
        Previous
      </Button>
      <Button
        variant="outline"
        size="sm"
        disabled={last >= page.total}
        onClick={() => onChange(page.offset + page.limit)}
      >
        Next
      </Button>
    </div>
  );
}

const STATUS = {
  success: ["Success", "text-added"],
  passed: ["Passed", "text-added"],
  partial: ["Partial", "text-changed"],
  error: ["Error", "text-dropped"],
  failed: ["Failed", "text-dropped"],
} as const;

export function Status({ value }: { value: keyof typeof STATUS }) {
  const [label, color] = STATUS[value];
  return (
    <span className={cn("inline-flex items-center gap-1.5 whitespace-nowrap", color)}>
      <span className="size-1.5 rounded-full bg-current" aria-hidden />
      {label}
    </span>
  );
}

/** Mock data is always labelled, so it cannot pass for real Exa results. */
export function DataSource({ value }: { value: "live" | "mock" }) {
  return value === "mock" ? (
    <Badge variant="outline" className="border-changed/50 text-changed">
      Mock data
    </Badge>
  ) : (
    <Badge variant="outline">Live</Badge>
  );
}

export function Url({ url, className }: { url: string; className?: string }) {
  const href = safeHref(url);
  const text = url.replace(/^https?:\/\//i, "");
  if (!href) return <span className={cn("break-all", className)}>{url || "No URL"}</span>;
  return (
    <a
      href={href}
      target="_blank"
      rel="noreferrer"
      className={cn("break-all hover:text-brand hover:underline", className)}
    >
      {text}
      <ExternalLink className="ml-1 inline size-3 opacity-60" aria-label="(opens in a new tab)" />
    </a>
  );
}

export function ErrorText({ children }: { children?: string }) {
  return children ? (
    <p role="alert" className="text-destructive">
      {children}
    </p>
  ) : null;
}
