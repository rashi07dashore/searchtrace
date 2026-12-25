"use client";

import Link from "next/link";
import { Run } from "@/app/compare/compare";
import { CaseForm } from "@/components/case-form";
import { Async, PageHeader, Section } from "@/components/common";
import { ComparisonView } from "@/components/comparison-view";
import { buttonVariants } from "@/components/ui/button";
import { type Evidence, type InvestigationDetail, useApi } from "@/lib/api";
import { dateTime, FAILURE_TYPES, show } from "@/lib/format";

export function InvestigationPage({ id }: { id: string }) {
  const state = useApi<InvestigationDetail>(`/investigations/${id}`);
  return (
    <>
      <PageHeader
        title={
          state.data
            ? `${FAILURE_TYPES[state.data.failure_type]}: ${state.data.task_name}`
            : "Investigation"
        }
        back={{ href: "/investigations", label: "Investigations" }}
        description={
          state.data && (
            <>
              {state.data.description && <p>{state.data.description}</p>}
              <p className="mt-1 text-xs">
                {state.data.project_name} · {dateTime(state.data.created_at)}
              </p>
            </>
          )
        }
      >
        {state.data && (
          <a href="#case" className={buttonVariants({ size: "sm" })}>
            Convert to regression test
          </a>
        )}
      </PageHeader>
      <Async state={state}>{(item) => <Report investigation={item} />}</Async>
    </>
  );
}

function Report({ investigation }: { investigation: InvestigationDetail }) {
  const { report } = investigation;
  const { differences } = report.comparison;
  return (
    <>
      <p className="mb-6 max-w-prose text-base">{report.summary}</p>
      <div className="mb-8 grid gap-3 sm:grid-cols-2">
        <Run title="Baseline (known good)" run={investigation.baseline} />
        <Run title="Failed run" run={investigation.failed} />
      </div>

      <Section
        title="Observed differences"
        description="Facts from the two captures. Each links to the stored values behind it."
      >
        <ol className="divide-y rounded-lg border">
          {differences.map((item) => (
            <li key={item.id} id={item.id} className="scroll-mt-4 px-4 py-3 target:bg-brand/15">
              <p className="text-xs text-muted-foreground">{item.label}</p>
              <p className="break-words">{item.summary}</p>
              <p className="mt-1 flex flex-wrap gap-x-4 text-xs">
                {item.evidence.map((evidence, index) => (
                  <EvidenceLink key={index} evidence={evidence} />
                ))}
              </p>
            </li>
          ))}
          {differences.length === 0 && (
            <li className="px-4 py-3 text-muted-foreground">Nothing captured differs.</li>
          )}
        </ol>
      </Section>

      <Section
        title="Possible contributing factors"
        description="Explanations that fit the facts above. None of them is confirmed."
      >
        {report.hypotheses.length === 0 ? (
          <p className="text-muted-foreground">The captured data does not suggest any.</p>
        ) : (
          <ul className="space-y-3">
            {report.hypotheses.map((item) => (
              <li key={item.statement} className="rounded-lg border border-dashed p-4">
                <p className="max-w-prose">{item.statement}</p>
                <p className="mt-2 max-w-prose text-muted-foreground">
                  To test it: {item.how_to_test}
                </p>
                <Basis ids={item.based_on} labels={differences} />
              </li>
            ))}
          </ul>
        )}
      </Section>

      {report.recommendations.length > 0 && (
        <Section title="Recommended next steps">
          <ul className="max-w-prose list-disc space-y-1.5 pl-5">
            {report.recommendations.map((item) => (
              <li key={item.text}>{item.text}</li>
            ))}
          </ul>
        </Section>
      )}

      <CaseForm investigation={investigation} />

      <h2 className="mt-10 mb-4 border-t pt-6 text-base font-semibold">Full comparison</h2>
      <ComparisonView comparison={report.comparison} />
    </>
  );
}

function EvidenceLink({ evidence }: { evidence: Evidence }) {
  const value = show(evidence.value);
  return (
    <Link
      href={`/executions/${evidence.execution_id}${evidence.record_id ? `#${evidence.record_id}` : ""}`}
      className="text-brand hover:underline"
      title={value}
    >
      {evidence.side === "baseline" ? "Baseline" : "Failed run"} {evidence.record}:{" "}
      <span className="font-mono">
        {evidence.field} = {value.length > 40 ? `${value.slice(0, 40)}…` : value}
      </span>
    </Link>
  );
}

function Basis(props: {
  ids: string[];
  labels: InvestigationDetail["report"]["comparison"]["differences"];
}) {
  const names = new Map(props.labels.map((item) => [item.id, item.summary]));
  return (
    <details className="mt-2 text-xs">
      <summary className="cursor-pointer text-muted-foreground">
        Based on {props.ids.length} observed {props.ids.length === 1 ? "difference" : "differences"}
      </summary>
      <ul className="mt-1.5 space-y-1">
        {props.ids.map((id) => (
          <li key={id}>
            <a href={`#${id}`} className="text-brand hover:underline">
              {names.get(id) ?? id}
            </a>
          </li>
        ))}
      </ul>
    </details>
  );
}
