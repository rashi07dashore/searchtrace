"use client";

import Link from "next/link";
import { Async, Code, Empty, PageHeader, Section } from "@/components/common";
import { DailyChart } from "@/components/daily-chart";
import { InvestigationList } from "@/components/investigation-list";
import { RunList } from "@/components/run-list";
import { type Overview, query, useApi } from "@/lib/api";
import { duration } from "@/lib/format";
import { useProject } from "@/lib/project";

export function OverviewPage() {
  const state = useApi<Overview>(`/overview${query({ project_id: useProject() })}`);
  return (
    <>
      <PageHeader title="Overview" />
      <Async state={state}>
        {(data) => (data.total_executions === 0 ? <GettingStarted /> : <Content data={data} />)}
      </Async>
    </>
  );
}

function Content({ data }: { data: Overview }) {
  const tiles: [string, string, string][] = [
    ["Executions", data.total_executions.toLocaleString(), "/executions"],
    ["Failed searches", data.failed_executions.toLocaleString(), "/executions?status=error"],
    ["With failed fetches", data.partial_executions.toLocaleString(), "/executions?status=partial"],
    ["Investigations", data.investigation_count.toLocaleString(), "/investigations"],
    ["Reproduction cases", data.case_count.toLocaleString(), "/reproduction-cases"],
  ];
  return (
    <>
      <ul className="mb-8 grid grid-cols-2 gap-px overflow-hidden rounded-lg border bg-border lg:grid-cols-3">
        {tiles.map(([name, value, href]) => (
          <li key={name} className="bg-card">
            <Link href={href} className="block p-4 hover:bg-muted">
              <span className="text-xs text-muted-foreground">{name}</span>
              <span className="mt-1 block text-2xl font-medium tabular-nums">{value}</span>
            </Link>
          </li>
        ))}
        <li className="bg-card p-4">
          <span className="text-xs text-muted-foreground">Average search time</span>
          <span className="mt-1 block text-2xl font-medium tabular-nums">
            {duration(data.average_duration_ms)}
          </span>
        </li>
      </ul>
      <Section title="Executions per day">
        <DailyChart days={data.daily} />
      </Section>
      <Section title="Recent investigations">
        {data.recent_investigations.length ? (
          <InvestigationList items={data.recent_investigations} />
        ) : (
          <Empty title="No investigations yet">
            Select two executions and compare them to start one.
          </Empty>
        )}
      </Section>
      <Section title="Recent regression runs">
        {data.recent_runs.length ? (
          <RunList items={data.recent_runs} />
        ) : (
          <Empty title="No regression runs yet">
            Convert an investigation to a regression test, then run it.
          </Empty>
        )}
      </Section>
    </>
  );
}

function GettingStarted() {
  return (
    <Empty title="No searches captured yet">
      <p>Run the example agent on mock data. It needs no key and costs nothing.</p>
      <p className="mt-3">
        <Code>uv run python examples/research-agent/agent.py --api</Code>
      </p>
    </Empty>
  );
}
