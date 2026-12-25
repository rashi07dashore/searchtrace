"use client";

import { cn } from "cn";
import { Empty, Section, Status, Url } from "@/components/common";
import { RankChart } from "@/components/rank-chart";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { Comparison } from "@/lib/api";
import { duration, show } from "@/lib/format";

const CONTENT = {
  same: ["Unchanged", ""],
  changed: ["Changed", "text-changed"],
  not_comparable: ["Not comparable", "text-muted-foreground"],
  not_captured: ["Not captured", "text-muted-foreground"],
} as const;

export function ComparisonView({ comparison }: { comparison: Comparison }) {
  const { metrics, latency } = comparison;
  const facts: [string, string, string?][] = [
    ["Request", comparison.request_identical ? "Identical" : "Changed"],
    [
      "Source overlap",
      metrics.overlap === null ? "Not compared" : `${Math.round(metrics.overlap * 100)}%`,
      metrics.overlap === null ? undefined : `${metrics.common} shared`,
    ],
    ["Added / dropped", `+${metrics.added} / −${metrics.dropped}`],
    [
      "Search time",
      duration(latency.candidate_ms),
      `was ${duration(latency.baseline_ms)}`,
    ],
  ];
  const domains = comparison.domains.filter((d) => d.baseline_count !== d.candidate_count);

  return (
    <>
      <dl className="mb-8 grid grid-cols-2 gap-px overflow-hidden rounded-lg border bg-border lg:grid-cols-4">
        {facts.map(([name, value, note]) => (
          <div key={name} className="bg-card p-4">
            <dt className="text-xs text-muted-foreground">{name}</dt>
            <dd className="mt-1 text-lg font-medium tabular-nums">{value}</dd>
            {note && <dd className="text-xs text-muted-foreground">{note}</dd>}
          </div>
        ))}
      </dl>

      {!comparison.request_identical && (
        <Section title="Request differences">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Setting</TableHead>
                <TableHead>Baseline</TableHead>
                <TableHead>Other run</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {comparison.baseline_query !== comparison.candidate_query && (
                <Change
                  name="query"
                  before={comparison.baseline_query}
                  after={comparison.candidate_query}
                />
              )}
              {comparison.parameters.map((item) => (
                <Change
                  key={item.path}
                  name={item.path}
                  before={show(item.baseline)}
                  after={show(item.candidate)}
                />
              ))}
            </TableBody>
          </Table>
        </Section>
      )}

      <Section title="Sources">
        {comparison.sources.length === 0 ? (
          <Empty title="No sources to compare" />
        ) : (
          <>
            <RankChart sources={comparison.sources} />
            <Table className="mt-4">
              <TableHeader>
                <TableRow>
                  <TableHead>Source</TableHead>
                  <TableHead className="text-right">Baseline</TableHead>
                  <TableHead className="text-right">Other run</TableHead>
                  <TableHead>Change</TableHead>
                  <TableHead>Content</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {comparison.sources.map((item) => (
                  <TableRow key={item.canonical_url}>
                    <TableCell className="whitespace-normal">
                      <Url url={item.canonical_url} />
                    </TableCell>
                    <TableCell className="text-right tabular-nums">
                      {item.baseline_rank ?? "–"}
                    </TableCell>
                    <TableCell className="text-right tabular-nums">
                      {item.candidate_rank ?? "–"}
                    </TableCell>
                    <TableCell>
                      <Movement presence={item.presence} change={item.rank_change} />
                    </TableCell>
                    <TableCell className={CONTENT[item.content][1]}>
                      {CONTENT[item.content][0]}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </>
        )}
      </Section>

      {domains.length > 0 && (
        <Section title="Results per domain">
          <ul className="space-y-1">
            {domains.map((item) => (
              <li key={item.domain}>
                {item.domain || "Unknown"}{" "}
                <span className="text-muted-foreground tabular-nums">
                  {item.baseline_count} → {item.candidate_count}
                </span>
              </li>
            ))}
          </ul>
        </Section>
      )}

      {comparison.fetches.length > 0 && (
        <Section title="Page fetches">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Page</TableHead>
                <TableHead>Baseline</TableHead>
                <TableHead>Other run</TableHead>
                <TableHead>Content</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {comparison.fetches.map((item) => (
                <TableRow key={item.canonical_url}>
                  <TableCell className="whitespace-normal">
                    <Url url={item.canonical_url} />
                  </TableCell>
                  <TableCell>
                    {item.baseline ? <Status value={item.baseline} /> : "Not fetched"}
                  </TableCell>
                  <TableCell>
                    {item.candidate ? <Status value={item.candidate} /> : "Not fetched"}
                    {item.candidate_error && (
                      <span className="block text-xs text-dropped">{item.candidate_error}</span>
                    )}
                  </TableCell>
                  <TableCell className={CONTENT[item.content][1]}>
                    {CONTENT[item.content][0]}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Section>
      )}

      {comparison.citations.length > 0 && (
        <Section title="Citations">
          <ul className="space-y-1.5">
            {comparison.citations.map((item) => (
              <li key={item.canonical_url} className="flex flex-wrap items-baseline gap-x-3">
                <Movement presence={item.presence} change={0} same="Kept" />
                <Url url={item.canonical_url} />
                {item.presence !== "dropped" && !item.retrieved_by_candidate && (
                  <span className="text-dropped">not retrieved by this run</span>
                )}
              </li>
            ))}
          </ul>
        </Section>
      )}

      {comparison.limitations.length > 0 && (
        <Section title="What this comparison cannot tell">
          <ul className="max-w-prose list-disc space-y-1 pl-5 text-muted-foreground">
            {comparison.limitations.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        </Section>
      )}
    </>
  );
}

function Change({ name, before, after }: { name: string; before: string; after: string }) {
  return (
    <TableRow>
      <TableCell className="font-mono text-xs">{name}</TableCell>
      <TableCell className="whitespace-normal">{before}</TableCell>
      <TableCell className="whitespace-normal text-changed">{after}</TableCell>
    </TableRow>
  );
}

function Movement(props: {
  presence: "common" | "added" | "dropped";
  change: number | null;
  same?: string;
}) {
  const { presence, change } = props;
  if (presence === "added") return <span className="text-added">Added</span>;
  if (presence === "dropped") return <span className="text-dropped">Dropped</span>;
  if (!change) return <span className="text-muted-foreground">{props.same ?? "Same rank"}</span>;
  return (
    <span className={cn("whitespace-nowrap text-changed tabular-nums")}>
      {change > 0 ? `Up ${change}` : `Down ${-change}`}
    </span>
  );
}
