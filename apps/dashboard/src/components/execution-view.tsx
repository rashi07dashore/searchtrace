"use client";

import { useEffect } from "react";
import { cn } from "cn";
import { DataSource, Empty, Section, Status, Url } from "@/components/common";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { ExecutionRecord } from "@/lib/api";
import { dateTime, duration, flatten, plural, show } from "@/lib/format";

/** Everything captured for one search. ``highlight`` is the record ID to scroll to. */
export function ExecutionView({
  record,
  highlight,
}: {
  record: ExecutionRecord;
  highlight?: string;
}) {
  useEffect(() => {
    if (highlight) document.getElementById(highlight)?.scrollIntoView({ block: "center" });
  }, [highlight]);
  const mark = (id: string) => ({
    id,
    className: cn(id === highlight && "bg-brand/15 hover:bg-brand/20"),
  });
  const snapshot = record.snapshot;
  const facts: [string, React.ReactNode][] = [
    ["Status", <Status key="s" value={record.status} />],
    ["Data", <DataSource key="d" value={record.data_source} />],
    ["Started", dateTime(record.started_at)],
    ["Search time", duration(record.duration_ms)],
    ["Application version", record.application_version ?? "not recorded"],
    ["Capture mode", record.capture_mode],
  ];

  return (
    <>
      <dl className="mb-8 grid grid-cols-2 gap-x-6 gap-y-3 rounded-lg border bg-card p-4 sm:grid-cols-3 lg:grid-cols-6">
        {facts.map(([name, value]) => (
          <div key={name}>
            <dt className="text-xs text-muted-foreground">{name}</dt>
            <dd className="mt-0.5">{value}</dd>
          </div>
        ))}
      </dl>

      {record.error && (
        <div role="alert" className="mb-8 rounded-lg border border-dropped/40 p-4">
          <p className="font-medium text-dropped">
            {record.error.type}
            {record.error.http_status ? ` (HTTP ${record.error.http_status})` : ""}
          </p>
          <p className="mt-1 font-mono text-xs break-words">{record.error.message}</p>
        </div>
      )}

      <Section title="Request">
        <div className="rounded-lg border">
          <p className="border-b px-4 py-3 text-base">{record.query}</p>
          <dl className="grid gap-x-6 gap-y-1.5 px-4 py-3 font-mono text-xs sm:grid-cols-2">
            {flatten(record.parameters).map(([path, value]) => (
              <div key={path} className="flex flex-wrap gap-2">
                <dt className="text-muted-foreground">{path}</dt>
                <dd className="break-all">{show(value)}</dd>
              </div>
            ))}
          </dl>
        </div>
      </Section>

      <Section title={snapshot ? plural(snapshot.result_count, "result") : "Results"}>
        {!snapshot ? (
          <Empty title="No results were captured">The search did not complete.</Empty>
        ) : !snapshot.results?.length ? (
          <Empty title="The search returned nothing" />
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-12">Rank</TableHead>
                <TableHead>Source</TableHead>
                <TableHead className="hidden sm:table-cell">Published</TableHead>
                <TableHead className="hidden md:table-cell">Content hash</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {snapshot.results.map((item) => (
                <TableRow key={item.id} {...mark(item.id!)}>
                  <TableCell className="tabular-nums">{item.rank}</TableCell>
                  <TableCell className="whitespace-normal">
                    <p>{item.title || "Untitled"}</p>
                    <Url url={item.original_url} className="text-xs text-muted-foreground" />
                    {item.highlights?.map((text, index) => (
                      <p key={index} className="mt-1 max-w-prose text-xs text-muted-foreground">
                        “{text}”
                      </p>
                    ))}
                  </TableCell>
                  <TableCell className="hidden sm:table-cell">
                    {item.published_at?.slice(0, 10) ?? "unknown"}
                  </TableCell>
                  <TableCell className="hidden font-mono text-xs md:table-cell">
                    <Hash fingerprint={item.fingerprint} />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Section>

      {!!record.fetches?.length && (
        <Section title={plural(record.fetches.length, "page fetch", "page fetches")}>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Page</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="hidden sm:table-cell">Batch time</TableHead>
                <TableHead className="hidden md:table-cell">Content hash</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {record.fetches.map((item) => (
                <TableRow key={item.id} {...mark(item.id!)}>
                  <TableCell className="whitespace-normal">
                    <Url url={item.original_url} />
                    {item.error && (
                      <p className="mt-1 text-xs text-dropped">
                        {item.error.type}: {item.error.message}
                      </p>
                    )}
                  </TableCell>
                  <TableCell>
                    <Status value={item.status} />
                  </TableCell>
                  <TableCell className="hidden sm:table-cell">
                    {duration(item.duration_ms)}
                  </TableCell>
                  <TableCell className="hidden font-mono text-xs md:table-cell">
                    <Hash fingerprint={item.fingerprint} />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Section>
      )}

      {record.answer && (
        <Section title="Answer">
          <div className="rounded-lg border p-4">
            {record.answer.text ? (
              <p className="max-w-prose whitespace-pre-line">{record.answer.text}</p>
            ) : (
              <p className="text-muted-foreground">
                The text was not stored because this was captured in metadata mode (
                {record.answer.content_length.toLocaleString()} characters).
              </p>
            )}
            {!!record.citations?.length && (
              <ol className="mt-3 list-decimal space-y-1 border-t pt-3 pl-5">
                {record.citations.map((item) => (
                  <li key={item.id} {...mark(item.id!)}>
                    <Url url={item.original_url} />
                  </li>
                ))}
              </ol>
            )}
          </div>
        </Section>
      )}
    </>
  );
}

function Hash({
  fingerprint,
}: {
  fingerprint?: { content_hash: string; kind: string; content_length: number } | null;
}) {
  if (!fingerprint) return <span className="text-muted-foreground">not captured</span>;
  return (
    <span title={fingerprint.content_hash}>
      {fingerprint.content_hash.slice(0, 10)}{" "}
      <span className="text-muted-foreground">
        {fingerprint.kind}, {fingerprint.content_length.toLocaleString()} chars
      </span>
    </span>
  );
}
