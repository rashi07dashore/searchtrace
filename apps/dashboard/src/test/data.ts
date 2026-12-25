import type {
  CaseDetail,
  CaseRun,
  Comparison,
  ExecutionRecord,
  ExecutionSummary,
  ExperimentDetail,
  InvestigationDetail,
  Page,
  SessionDetail,
} from "@/lib/api";

const NOW = "2026-06-01T10:00:00Z";
export const KEPT = "https://docs.example/kept";
export const GONE = "https://docs.example/gone";
export const NEW = "https://blog.example/new";

export const page = <T>(...items: T[]): Page<T> => ({
  items,
  total: items.length,
  limit: 25,
  offset: 0,
});

export const summary = (id: string, extra: Partial<ExecutionSummary> = {}): ExecutionSummary => ({
  id,
  session_id: "s1",
  project_id: "p1",
  task_name: "Research task",
  execution_name: "search 1",
  query: `query ${id}`,
  search_type: "auto",
  data_source: "mock",
  status: "success",
  started_at: NOW,
  duration_ms: 420,
  result_count: 2,
  application_version: null,
  ...extra,
});

export const record: ExecutionRecord = {
  id: "e1",
  session_id: "s1",
  execution_name: "search 1",
  query: "what changed",
  provider: "exa",
  data_source: "mock",
  capture_mode: "metadata",
  search_type: "auto",
  parameters: { type: "auto", contents: { text: true } },
  application_version: "1.0",
  started_at: NOW,
  completed_at: NOW,
  status: "partial",
  duration_ms: 420,
  error: null,
  metadata: {},
  snapshot: {
    id: "n1",
    captured_at: NOW,
    request_fingerprint: "f",
    response_metadata: {},
    schema_version: 1,
    result_count: 1,
    results: [
      {
        id: "r1",
        original_url: KEPT,
        canonical_url: KEPT,
        domain: "docs.example",
        title: "Kept page",
        rank: 1,
        published_at: "2026-01-02T00:00:00Z",
        highlights: [],
        metadata: {},
        fingerprint: null,
      },
    ],
  },
  fetches: [
    {
      id: "f1",
      original_url: KEPT,
      canonical_url: KEPT,
      domain: "docs.example",
      status: "error",
      duration_ms: 90,
      fingerprint: null,
      error: { type: "CRAWL_TIMEOUT", message: "Too slow", http_status: 504 },
      metadata: {},
    },
  ],
  citations: [
    {
      id: "c1",
      original_url: "javascript:alert(1)",
      canonical_url: "javascript:alert(1)",
      domain: "",
      metadata: {},
    },
  ],
  answer: { content_hash: "h", content_length: 1234, text: null },
};

export const session: SessionDetail = {
  id: "s1",
  project_id: "p1",
  project_name: "demo",
  task_name: "Research task",
  original_question: "What changed?",
  created_at: NOW,
  metadata: {},
  execution_count: 1,
  failure_count: 1,
  executions: [record],
};

export const comparison: Comparison = {
  baseline_id: "a",
  candidate_id: "b",
  request_identical: false,
  baseline_query: "same",
  candidate_query: "same",
  parameters: [{ path: "type", baseline: "auto", candidate: "lite" }],
  sources: [
    {
      canonical_url: KEPT,
      domain: "docs.example",
      title: "Kept",
      presence: "common",
      baseline_rank: 3,
      candidate_rank: 1,
      rank_change: 2,
      content: "changed",
    },
    {
      canonical_url: NEW,
      domain: "blog.example",
      title: "New",
      presence: "added",
      baseline_rank: null,
      candidate_rank: 2,
      rank_change: null,
      content: "not_captured",
    },
    {
      canonical_url: GONE,
      domain: "docs.example",
      title: "Gone",
      presence: "dropped",
      baseline_rank: 1,
      candidate_rank: null,
      rank_change: null,
      content: "not_captured",
    },
  ],
  domains: [{ domain: "blog.example", baseline_count: 0, candidate_count: 1 }],
  fetches: [],
  citations: [],
  answer: "not_captured",
  metrics: {
    baseline_count: 2,
    candidate_count: 2,
    common: 1,
    added: 1,
    dropped: 1,
    overlap: 1 / 3,
    shared_order_kept: null,
  },
  latency: { baseline_ms: 100, candidate_ms: 1500, change_ms: 1400 },
  differences: [
    {
      id: "source_dropped:1",
      kind: "source_dropped",
      label: "Observed source-set difference",
      summary: `${GONE} was rank 1 and is no longer in the results.`,
      evidence: [
        {
          side: "baseline",
          execution_id: "a",
          record: "result",
          record_id: "r9",
          field: "rank",
          value: 1,
        },
      ],
    },
  ],
  limitations: ["Content was not captured in both runs for 2 pages."],
};

export const investigation: InvestigationDetail = {
  id: "i1",
  project_id: "p1",
  project_name: "demo",
  session_id: "s1",
  task_name: "Research task",
  failure_type: "missing_source",
  description: "The guide is gone.",
  summary: "The request changed.",
  difference_count: 1,
  data_source: "mock",
  created_at: NOW,
  baseline: summary("a"),
  failed: summary("b"),
  report: {
    report_version: 1,
    summary: "The request changed.",
    comparison,
    hypotheses: [
      {
        statement: "The changed request may have contributed.",
        based_on: ["source_dropped:1"],
        how_to_test: "Restore one setting.",
      },
    ],
    recommendations: [{ text: "Check the change.", based_on: ["source_dropped:1"] }],
  },
};

export const run: CaseRun = {
  id: "run1",
  reproduction_case_id: "c1",
  case_name: "Guide stays",
  execution_id: "b",
  status: "failed",
  overrides: { query: null, parameters: { type: "lite" } },
  created_at: NOW,
  result: {
    status: "failed",
    summary: "1 of 1 checks failed.",
    checks: [
      {
        name: "expected_sources",
        status: "failed",
        message: "0 of 1 expected sources in the results; 1 needed.",
        details: [`${GONE} was not returned`],
      },
    ],
    metrics: null,
    snapshot: {
      as_of: "2026-06-01",
      note: "Page content is pinned, but ranking is not.",
      pages: [{ url: GONE, status: "unavailable", reason: "Exa has no version stored." }],
    },
  },
};

export const reproduction: CaseDetail = {
  id: "c1",
  project_id: "p1",
  project_name: "demo",
  failure_report_id: "i1",
  name: "Guide stays",
  original_question: null,
  query: "what changed",
  data_source: "mock",
  search_parameters: { type: "auto", contents: { text: true } },
  expectations: { expected_urls: [GONE], top_k: 5 },
  snapshot_as_of: null,
  created_at: NOW,
  run_count: 1,
  last_status: "failed",
  baseline_execution_id: "a",
  runs: [run],
};

const relevance = {
  k: 2,
  labelled: 1,
  found: 1,
  recall_at_k: 1,
  precision_at_k: 0.5,
  reciprocal_rank: 1,
};

export const experiment: ExperimentDetail = {
  id: "x1",
  project_id: "p1",
  project_name: "demo",
  name: "Try lite",
  query: "what changed",
  data_source: "mock",
  variant_count: 1,
  created_at: NOW,
  search_parameters: { type: "auto" },
  relevant_urls: [KEPT],
  notes: ["Different results are not better results."],
  variants: [
    {
      id: "v0",
      name: "Control",
      overrides: {},
      execution_id: "a",
      status: "success",
      duration_ms: 100,
      changed_settings: [],
      comparison: null,
      relevance,
    },
    {
      id: "v1",
      name: "Lite",
      overrides: { parameters: { type: "lite" } },
      execution_id: "b",
      status: "success",
      duration_ms: 50,
      changed_settings: ["type"],
      comparison,
      relevance,
    },
  ],
};
