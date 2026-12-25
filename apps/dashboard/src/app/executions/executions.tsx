"use client";

import { GitCompareArrows } from "lucide-react";
import { useRouter } from "next/navigation";
import { useDeferredValue, useState } from "react";
import { Async, Empty, PageHeader, Pager } from "@/components/common";
import { ExecutionTable } from "@/components/execution-table";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { type ExecutionSummary, type Page, query, useApi } from "@/lib/api";
import { dateTime } from "@/lib/format";
import { useProject } from "@/lib/project";

export function ExecutionsPage({ initialStatus }: { initialStatus: string }) {
  const router = useRouter();
  const project = useProject();
  const [filters, setFilters] = useState({ status: initialStatus, data_source: "", q: "" });
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState<ExecutionSummary[]>([]);
  const applied = useDeferredValue(filters);
  const state = useApi<Page<ExecutionSummary>>(
    `/executions${query({ ...applied, q: applied.q.trim(), project_id: project, offset })}`,
  );
  const filter = (change: Partial<typeof filters>) => {
    setFilters({ ...filters, ...change });
    setOffset(0);
  };
  const toggle = (item: ExecutionSummary) =>
    setSelected((current) =>
      current.some((other) => other.id === item.id)
        ? current.filter((other) => other.id !== item.id)
        : [...current, item],
    );
  // The older run is the more likely known-good one. The next page can swap them.
  const [baseline, other] = [...selected].sort((a, b) => a.started_at.localeCompare(b.started_at));

  return (
    <>
      <PageHeader title="Executions" description="Select two to compare them." />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Input
          type="search"
          aria-label="Search queries"
          placeholder="Search queries"
          className="w-full sm:w-64"
          value={filters.q}
          onChange={(event) => filter({ q: event.target.value })}
        />
        <NativeSelect
          aria-label="Status"
          value={filters.status}
          onChange={(event) => filter({ status: event.target.value })}
        >
          <NativeSelectOption value="">Any status</NativeSelectOption>
          <NativeSelectOption value="success">Success</NativeSelectOption>
          <NativeSelectOption value="partial">Partial</NativeSelectOption>
          <NativeSelectOption value="error">Error</NativeSelectOption>
        </NativeSelect>
        <NativeSelect
          aria-label="Data source"
          value={filters.data_source}
          onChange={(event) => filter({ data_source: event.target.value })}
        >
          <NativeSelectOption value="">Live and mock</NativeSelectOption>
          <NativeSelectOption value="live">Live only</NativeSelectOption>
          <NativeSelectOption value="mock">Mock only</NativeSelectOption>
        </NativeSelect>
      </div>
      {selected.length > 0 && (
        <div className="sticky top-2 z-10 mb-4 flex flex-wrap items-center gap-3 rounded-lg border border-brand/40 bg-popover px-4 py-2.5">
          <p className="min-w-0 flex-1">
            {other
              ? `Baseline: the run from ${dateTime(baseline.started_at)}`
              : "Select one more execution."}
          </p>
          <Button variant="ghost" size="sm" onClick={() => setSelected([])}>
            Clear
          </Button>
          <Button
            size="sm"
            disabled={!other}
            onClick={() =>
              router.push(`/compare${query({ baseline: baseline.id, other: other.id })}`)
            }
          >
            <GitCompareArrows aria-hidden /> Compare
          </Button>
        </div>
      )}
      <Async state={state}>
        {(page) =>
          page.total === 0 ? (
            <Empty title="No executions match" />
          ) : (
            <>
              <ExecutionTable items={page.items} selected={selected} onToggle={toggle} />
              <Pager page={page} onChange={setOffset} />
            </>
          )
        }
      </Async>
    </>
  );
}
