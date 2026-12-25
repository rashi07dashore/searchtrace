"use client";

import { Async, Code, PageHeader, Section } from "@/components/common";
import { type ServerInfo, useApi } from "@/lib/api";

export function SettingsPage() {
  const state = useApi<ServerInfo>("/server");
  return (
    <>
      <PageHeader
        title="Settings"
        description={
          <>
            Settings come from environment variables or <Code>.env</Code>. Restart the API after
            changing them.
          </>
        }
      />
      <Async state={state}>{(info) => <Details info={info} />}</Async>
    </>
  );
}

function Details({ info }: { info: ServerInfo }) {
  const rows: [string, React.ReactNode, React.ReactNode][] = [
    [
      "Exa API key",
      info.exa_key_configured ? (
        <span className="text-added">Configured</span>
      ) : (
        <span className="text-changed">Not configured</span>
      ),
      <>
        Set <Code>EXA_API_KEY</Code> for live searches. Mock mode works without it. The key never
        leaves the API server.
      </>,
    ],
    [
      "Capture mode",
      info.capture_mode,
      info.capture_mode === "metadata"
        ? "Searches run by the server store URLs, titles, ranks and hashes, but no page text."
        : "Searches run by the server also store page text and highlights.",
    ],
    [
      "Retention",
      info.retention_days ? `${info.retention_days} days` : "Kept until you delete it",
      <>
        Set <Code>SEARCHTRACE_RETENTION_DAYS</Code> to limit it.
      </>,
    ],
    ["Database", info.database === "sqlite" ? "SQLite" : "PostgreSQL", null],
    ["Environment", info.environment, null],
    ["Version", info.version, null],
  ];
  return (
    <>
      <dl className="mb-8 divide-y rounded-lg border">
        {rows.map(([name, value, help]) => (
          <div key={name} className="grid gap-1 px-4 py-3 sm:grid-cols-[10rem_12rem_1fr]">
            <dt className="text-muted-foreground">{name}</dt>
            <dd>{value}</dd>
            {help && <dd className="text-muted-foreground">{help}</dd>}
          </div>
        ))}
      </dl>
      <Section title="Capture searches from your agent">
        <pre className="overflow-x-auto rounded-lg border bg-card p-4 font-mono text-xs leading-relaxed">
          {SNIPPET}
        </pre>
      </Section>
    </>
  );
}

const SNIPPET = `from exa_py import Exa
from searchtrace import SearchTrace

with SearchTrace.connect(project="my-agent") as tracer:
    with tracer.session("Research task", question="...") as session:
        exa = session.wrap(Exa())   # reads EXA_API_KEY
        exa.search("your query")    # captured; returns what Exa returns`;
