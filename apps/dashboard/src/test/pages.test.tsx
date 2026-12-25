import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import { ComparePage } from "@/app/compare/compare";
import { ExecutionPage } from "@/app/executions/[id]/execution";
import { ExecutionsPage } from "@/app/executions/executions";
import { InvestigationPage } from "@/app/investigations/[id]/investigation";
import { InvestigationsPage } from "@/app/investigations/investigations";
import { OverviewPage } from "@/app/overview";
import { SessionPage } from "@/app/sessions/[id]/session";
import { SessionsPage } from "@/app/sessions/sessions";
import { SettingsPage } from "@/app/settings/settings";
import { Shell } from "@/components/shell";
import { comparison, GONE, investigation, page, record, run, session, summary } from "./data";
import { failure, render, stubApi } from "./render";
import { router } from "./setup";

test("sessions: lists, searches and pages", async () => {
  const user = userEvent.setup();
  const calls = stubApi({ "GET /sessions": { ...page(session), total: 60 } });
  render(<SessionsPage />);
  expect(screen.getByRole("status", { name: "Loading" })).toBeInTheDocument();
  expect(await screen.findByRole("link", { name: "Research task" })).toHaveAttribute(
    "href",
    "/sessions/s1",
  );
  await user.click(screen.getByRole("button", { name: "Next" }));
  await waitFor(() => expect(calls.at(-1)!.path).toContain("offset=25"));
  await user.type(screen.getByRole("searchbox"), "abc");
  await waitFor(() => expect(calls.at(-1)!.path).toBe("/sessions?q=abc&offset=0"));
});

test("errors can be retried", async () => {
  let attempts = 0;
  stubApi({
    "GET /sessions": () => (++attempts === 1 ? failure(502, "The API is not running.") : page()),
  });
  render(<SessionsPage />);
  expect(await screen.findByText("The API is not running.")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText("No sessions yet")).toBeInTheDocument();
});

test("session detail shows the timeline", async () => {
  stubApi({ "GET /sessions/s1": session });
  render(<SessionPage id="s1" />);
  expect(await screen.findByText("What changed?")).toBeInTheDocument();
  const timeline = screen.getByRole("list", { name: "Execution timeline" });
  expect(within(timeline).getByText("1 result in 420 ms")).toBeInTheDocument();
});

test("execution detail shows everything captured and labels mock data", async () => {
  stubApi({
    "GET /executions/e1": {
      project_id: "p1",
      project_name: "demo",
      task_name: "Research task",
      original_question: null,
      record,
    },
  });
  render(<ExecutionPage id="e1" />);
  expect(await screen.findByText("Mock data")).toBeInTheDocument();
  expect(screen.getByText("contents.text")).toBeInTheDocument();
  expect(screen.getByText("Kept page")).toBeInTheDocument();
  expect(screen.getByText("CRAWL_TIMEOUT: Too slow")).toBeInTheDocument();
  expect(screen.getByText(/metadata mode/)).toBeInTheDocument();
  // Captured URLs are untrusted: only web addresses may be links.
  expect(screen.getByText("javascript:alert(1)").closest("a")).toBeNull();
});

test("failed execution shows its error", async () => {
  const failed = {
    ...record,
    status: "error",
    snapshot: null,
    error: { type: "ValueError", message: "bad key", http_status: 401 },
  };
  stubApi({ "GET /executions/e1": { record: failed, project_name: "p", task_name: "t" } });
  render(<ExecutionPage id="e1" />);
  expect(await screen.findByRole("alert")).toHaveTextContent("ValueError (HTTP 401)bad key");
  expect(screen.getByText("No results were captured")).toBeInTheDocument();
});

test("executions: filters, and compares two with the older as baseline", async () => {
  const user = userEvent.setup();
  const calls = stubApi({
    "GET /executions": page(
      summary("new", { started_at: "2026-06-02T00:00:00Z" }),
      summary("old", { started_at: "2026-06-01T00:00:00Z" }),
      summary("third"),
    ),
  });
  render(<ExecutionsPage initialStatus="partial" />);
  const boxes = await screen.findAllByRole("checkbox");
  expect(calls[0].path).toContain("status=partial");
  await user.click(boxes[0]);
  expect(screen.getByRole("button", { name: "Compare" })).toBeDisabled();
  await user.click(boxes[1]);
  expect(boxes[2]).toHaveAttribute("aria-disabled", "true");
  await user.click(screen.getByRole("button", { name: "Compare" }));
  expect(router.push).toHaveBeenCalledWith("/compare?baseline=old&other=new");
  await user.selectOptions(screen.getByLabelText("Data source"), "live");
  await waitFor(() => expect(calls.at(-1)!.path).toContain("data_source=live"));
});

test("compare: shows differences and creates an investigation", async () => {
  const user = userEvent.setup();
  const calls = stubApi({
    "POST /executions/compare": { baseline: summary("a"), candidate: summary("b"), comparison },
    "POST /investigations": { id: "i1" },
  });
  render(<ComparePage baseline="a" other="b" />);
  expect(await screen.findByText("33%")).toBeInTheDocument();
  expect(screen.getByText("Up 2")).toBeInTheDocument();
  expect(screen.getByRole("cell", { name: "Dropped" })).toBeInTheDocument();
  expect(screen.getByRole("row", { name: "type auto lite" })).toBeInTheDocument();
  expect(screen.getByText(/not captured in both runs/)).toBeInTheDocument();
  expect(screen.getByRole("img", { name: /Rank of each source/ })).toBeInTheDocument();

  await user.selectOptions(screen.getByLabelText("What went wrong"), "Wrong answer");
  await user.type(screen.getByLabelText(/Description/), "Bad");
  await user.click(screen.getByRole("button", { name: "Create investigation" }));
  await waitFor(() => expect(router.push).toHaveBeenCalledWith("/investigations/i1"));
  expect(calls.at(-1)!.body).toEqual({
    baseline_execution_id: "a",
    failed_execution_id: "b",
    failure_type: "wrong_answer",
    description: "Bad",
  });
});

test("compare: a failed save is shown and can be repeated", async () => {
  stubApi({
    "POST /executions/compare": { baseline: summary("a"), candidate: summary("b"), comparison },
    "POST /investigations": failure(500, "Something went wrong."),
  });
  render(<ComparePage baseline="a" other="b" />);
  const button = await screen.findByRole("button", { name: "Create investigation" });
  await userEvent.click(button);
  expect(await screen.findByRole("alert")).toHaveTextContent("Something went wrong.");
  expect(button).toBeEnabled();
});

test("compare: asks for two executions", () => {
  render(<ComparePage baseline="" other="" />);
  expect(screen.getByText("Choose two executions first")).toBeInTheDocument();
});

test("investigation: separates facts from possible factors and links evidence", async () => {
  stubApi({ "GET /investigations/i1": investigation });
  render(<InvestigationPage id="i1" />);
  expect(await screen.findByText("Observed differences")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Baseline result/ })).toHaveAttribute(
    "href",
    "/executions/a#r9",
  );
  expect(screen.getByText(/None of them is confirmed/)).toBeInTheDocument();
  expect(screen.getByText("Check the change.")).toBeInTheDocument();
  expect(screen.getAllByText(new RegExp(GONE)).length).toBeGreaterThan(0);
});

test("investigations: list and empty state", async () => {
  stubApi({ "GET /investigations": page() });
  const { unmount } = render(<InvestigationsPage />);
  expect(await screen.findByText("No investigations yet")).toBeInTheDocument();
  unmount();
  stubApi({ "GET /investigations": page(investigation) });
  render(<InvestigationsPage />);
  expect(
    await screen.findByRole("link", { name: "Missing source: Research task" }),
  ).toHaveAttribute("href", "/investigations/i1");
});

const overview = {
  total_executions: 7,
  failed_executions: 1,
  partial_executions: 2,
  average_duration_ms: 1250,
  investigation_count: 1,
  daily: [{ date: "2026-06-01", success: 4, partial: 2, error: 1 }],
  recent_investigations: [investigation],
  case_count: 1,
  recent_runs: [run],
};

test("overview: totals, and getting started when empty", async () => {
  stubApi({ "GET /overview": overview });
  const { unmount } = render(<OverviewPage />);
  expect(await screen.findByText("1.25 s")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Failed searches1" })).toHaveAttribute(
    "href",
    "/executions?status=error",
  );
  expect(screen.getByText("The guide is gone.")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Guide stays" })).toHaveAttribute(
    "href",
    "/reproduction-cases/c1",
  );
  unmount();
  stubApi({ "GET /overview": { ...overview, total_executions: 0 } });
  render(<OverviewPage />);
  expect(await screen.findByText("No searches captured yet")).toBeInTheDocument();
});

test("settings: says whether a key is configured", async () => {
  stubApi({
    "GET /server": {
      version: "0.1.0",
      environment: "development",
      database: "sqlite",
      capture_mode: "metadata",
      exa_key_configured: false,
      retention_days: null,
    },
  });
  render(<SettingsPage />);
  expect(await screen.findByText("Not configured")).toBeInTheDocument();
});

test("shell: the chosen project filters pages", async () => {
  const calls = stubApi({
    "GET /projects": page({ id: "p1", name: "demo", created_at: "2026-06-01T00:00:00Z" }),
    "GET /sessions": page(session),
  });
  render(
    <Shell>
      <SessionsPage />
    </Shell>,
  );
  await screen.findByRole("option", { name: "demo" });
  await userEvent.selectOptions(screen.getByLabelText("Project"), "demo");
  await waitFor(() => expect(calls.at(-1)!.path).toContain("project_id=p1"));
  expect(screen.getByRole("link", { name: "Sessions" })).toHaveAttribute("aria-current", "page");
});
