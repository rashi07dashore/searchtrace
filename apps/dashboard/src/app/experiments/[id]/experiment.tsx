"use client";

import Link from "next/link";
import { Async, DataSource, PageHeader, Section, Status, Url } from "@/components/common";
import { ComparisonView } from "@/components/comparison-view";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { type ExperimentDetail, useApi } from "@/lib/api";
import { dateTime, duration } from "@/lib/format";

const percent = (value: number | null | undefined) =>
  value == null ? "–" : `${Math.round(value * 100)}%`;

export function ExperimentPage({ id }: { id: string }) {
  const state = useApi<ExperimentDetail>(`/experiments/${id}`);
  const item = state.data;
  return (
    <>
      <PageHeader
        title={item?.name ?? "Experiment"}
        back={{ href: "/experiments", label: "Experiments" }}
        description={
          item && (
            <>
              <p>{item.query}</p>
              <p className="mt-1 flex items-center gap-3 text-xs">
                <DataSource value={item.data_source} />
                {item.project_name} · {dateTime(item.created_at)}
              </p>
            </>
          )
        }
      />
      <Async state={state}>{(data) => <Result item={data} />}</Async>
    </>
  );
}

function Result({ item }: { item: ExperimentDetail }) {
  const labelled = item.relevant_urls.length > 0;
  return (
    <>
      <Section title="Variants against the control">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Variant</TableHead>
              <TableHead>Changed</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className="text-right">Overlap</TableHead>
              <TableHead className="text-right">Added / dropped</TableHead>
              <TableHead className="text-right">Search time</TableHead>
              {labelled && <TableHead className="text-right">Recall</TableHead>}
              {labelled && <TableHead className="text-right">Precision</TableHead>}
              {labelled && <TableHead className="text-right">Reciprocal rank</TableHead>}
            </TableRow>
          </TableHeader>
          <TableBody>
            {item.variants.map((row) => {
              const metrics = row.comparison?.metrics;
              return (
                <TableRow key={row.id}>
                  <TableCell>
                    <Link
                      href={`/executions/${row.execution_id}`}
                      className="font-medium hover:text-brand hover:underline"
                    >
                      {row.name}
                    </Link>
                  </TableCell>
                  <TableCell className="font-mono text-xs whitespace-normal">
                    {row.changed_settings.join(", ") || "nothing"}
                  </TableCell>
                  <TableCell>
                    <Status value={row.status} />
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    {percent(metrics?.overlap)}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    {metrics ? `+${metrics.added} / −${metrics.dropped}` : "–"}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    {duration(row.duration_ms)}
                  </TableCell>
                  {labelled && (
                    <>
                      <TableCell className="text-right tabular-nums">
                        {percent(row.relevance?.recall_at_k)}
                      </TableCell>
                      <TableCell className="text-right tabular-nums">
                        {percent(row.relevance?.precision_at_k)}
                      </TableCell>
                      <TableCell className="text-right tabular-nums">
                        {row.relevance?.reciprocal_rank.toFixed(2) ?? "–"}
                      </TableCell>
                    </>
                  )}
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
        <ul className="mt-4 max-w-prose list-disc space-y-1 pl-5 text-muted-foreground">
          {item.notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      </Section>
      {labelled && (
        <Section title="Sources labelled relevant">
          <ul className="space-y-1">
            {item.relevant_urls.map((url) => (
              <li key={url}>
                <Url url={url} />
              </li>
            ))}
          </ul>
        </Section>
      )}
      {item.variants.map(
        (row) =>
          row.comparison && (
            <details key={row.id} className="mb-3 rounded-lg border">
              <summary className="cursor-pointer px-4 py-3 font-medium">
                {row.name}: full comparison with the control
              </summary>
              <div className="border-t p-4">
                <ComparisonView comparison={row.comparison} />
              </div>
            </details>
          ),
      )}
    </>
  );
}
