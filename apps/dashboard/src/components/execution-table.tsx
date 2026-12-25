"use client";

import Link from "next/link";
import { DataSource, Status } from "@/components/common";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { ExecutionSummary } from "@/lib/api";
import { dateTime, duration } from "@/lib/format";

export function ExecutionTable(props: {
  items: ExecutionSummary[];
  selected?: ExecutionSummary[];
  onToggle?: (item: ExecutionSummary) => void;
}) {
  const { items, selected = [], onToggle } = props;
  return (
    <Table>
      <TableHeader>
        <TableRow>
          {onToggle && (
            <TableHead className="w-8">
              <span className="sr-only">Select</span>
            </TableHead>
          )}
          <TableHead>Query</TableHead>
          <TableHead>Status</TableHead>
          <TableHead>Data</TableHead>
          <TableHead className="hidden text-right sm:table-cell">Results</TableHead>
          <TableHead className="hidden text-right lg:table-cell">Search time</TableHead>
          <TableHead className="hidden md:table-cell">Started</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {items.map((item) => {
          const checked = selected.some((other) => other.id === item.id);
          return (
            <TableRow key={item.id} data-state={checked ? "selected" : undefined}>
              {onToggle && (
                <TableCell>
                  <Checkbox
                    aria-label={`Select ${item.query}, started ${dateTime(item.started_at)}`}
                    checked={checked}
                    disabled={!checked && selected.length === 2}
                    onCheckedChange={() => onToggle(item)}
                  />
                </TableCell>
              )}
              <TableCell className="whitespace-normal">
                <Link href={`/executions/${item.id}`} className="hover:text-brand hover:underline">
                  {item.query}
                </Link>
                <p className="text-xs text-muted-foreground">
                  {item.task_name} · {item.execution_name}
                  {item.application_version && ` · version ${item.application_version}`}
                </p>
              </TableCell>
              <TableCell>
                <Status value={item.status} />
              </TableCell>
              <TableCell>
                <DataSource value={item.data_source} />
              </TableCell>
              <TableCell className="hidden text-right tabular-nums sm:table-cell">
                {item.result_count ?? "–"}
              </TableCell>
              <TableCell className="hidden text-right tabular-nums lg:table-cell">
                {duration(item.duration_ms)}
              </TableCell>
              <TableCell className="hidden md:table-cell">{dateTime(item.started_at)}</TableCell>
            </TableRow>
          );
        })}
      </TableBody>
    </Table>
  );
}
