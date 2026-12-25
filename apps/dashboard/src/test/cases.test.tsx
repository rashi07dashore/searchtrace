import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import { ExperimentPage } from "@/app/experiments/[id]/experiment";
import { ExperimentsPage } from "@/app/experiments/experiments";
import { NewExperimentPage } from "@/app/experiments/new/new-experiment";
import { InvestigationPage } from "@/app/investigations/[id]/investigation";
import { CasePage } from "@/app/reproduction-cases/[id]/case";
import { CasesPage } from "@/app/reproduction-cases/cases";
import { experiment, GONE, investigation, page, record, reproduction, run, summary } from "./data";
import { failure, render, stubApi } from "./render";
import { router } from "./setup";

test("an investigation becomes a regression test", async () => {
  const user = userEvent.setup();
  const calls = stubApi({
    "GET /investigations/i1": investigation,
    "POST /reproduction-cases": { id: "c1" },
  });
  render(<InvestigationPage id="i1" />);
  expect(await screen.findByLabelText(/Expected sources/)).toHaveValue(GONE);
  await user.type(screen.getByLabelText("Must be in the top"), "3");
  await user.type(screen.getByLabelText("Domains that must not appear"), "a.example, b.example");
  await user.click(screen.getByRole("button", { name: "Save regression test" }));
  await waitFor(() => expect(router.push).toHaveBeenCalledWith("/reproduction-cases/c1"));
  expect(calls.at(-1)!.body).toMatchObject({
    failure_report_id: "i1",
    request_from: "failed",
    expected_urls: [GONE],
    excluded_domains: ["a.example", "b.example"],
    thresholds: { top_k: 3, min_results: null },
    snapshot_as_of: null,
  });
});

test("cases: list and empty state", async () => {
  stubApi({ "GET /reproduction-cases": page() });
  const { unmount } = render(<CasesPage />);
  expect(await screen.findByText("No reproduction cases yet")).toBeInTheDocument();
  unmount();
  stubApi({ "GET /reproduction-cases": page(reproduction) });
  render(<CasesPage />);
  expect(await screen.findByRole("link", { name: "Guide stays" })).toBeInTheDocument();
  expect(screen.getByText("Failed")).toBeInTheDocument();
});

test("a case shows why it failed, and that ranking is not pinned", async () => {
  stubApi({ "GET /reproduction-cases/c1": reproduction, "GET /executions": page() });
  render(<CasePage id="c1" />);
  expect(await screen.findByText(`${GONE} was not returned`)).toBeInTheDocument();
  expect(screen.getByText("Changed: type = lite")).toBeInTheDocument();
  expect(screen.getByText(/ranking is not/)).toBeInTheDocument();
  expect(screen.getByText("Exa has no version stored.")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Compare with the baseline" })).toHaveAttribute(
    "href",
    "/compare?baseline=a&other=b",
  );
});

test("a case runs again, with a fix, and against an agent run", async () => {
  const user = userEvent.setup();
  let runs = 0;
  const calls = stubApi({
    "GET /reproduction-cases/c1": () => ({ ...reproduction, runs: runs ? [run] : [] }),
    "GET /executions": page(summary("e9")),
    "POST /reproduction-cases/c1/run": () => (runs++, run),
    "POST /reproduction-cases/c1/check": run,
  });
  const posted = () => calls.filter((call) => call.method === "POST").at(-1);
  render(<CasePage id="c1" />);
  expect(await screen.findByText("Never run")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Run again" }));
  expect(await screen.findByText("1 of 1 checks failed.")).toBeInTheDocument();
  expect(posted()!.body).toEqual({ overrides: { query: null, parameters: {} } });

  await user.type(screen.getByLabelText("Exclude domains"), "a.example");
  await user.type(screen.getByLabelText(/Maximum content age/), "24");
  await user.click(screen.getByRole("button", { name: "Run with changes" }));
  await waitFor(() =>
    expect(posted()!.body).toEqual({
      overrides: {
        query: null,
        parameters: {
          exclude_domains: ["a.example"],
          contents: { text: true, max_age_hours: 24 },
        },
      },
    }),
  );
  await user.selectOptions(await screen.findByLabelText("Captured execution"), "e9");
  await user.click(screen.getByRole("button", { name: "Check it" }));
  await waitFor(() => expect(posted()!.body).toEqual({ execution_id: "e9" }));
});

test("a live case warns about credits and explains a missing key", async () => {
  stubApi({
    "GET /reproduction-cases/c1": { ...reproduction, data_source: "live" },
    "GET /executions": page(),
    "POST /reproduction-cases/c1/run": failure(409, "Live searches need EXA_API_KEY."),
  });
  render(<CasePage id="c1" />);
  expect(await screen.findByText(/uses credits/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Run again" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("EXA_API_KEY");
});

test("a new experiment warns about changing several settings", async () => {
  const user = userEvent.setup();
  const calls = stubApi({
    "GET /executions/e1": { record },
    "POST /experiments": { id: "x1" },
  });
  render(<NewExperimentPage execution="e1" />);
  await user.type(await screen.findByLabelText("Name"), "Try lite");
  await user.selectOptions(screen.getByLabelText("Search type"), "lite");
  expect(screen.queryByText(/cannot tell which one/)).not.toBeInTheDocument();
  await user.type(screen.getByLabelText("Number of results"), "5");
  expect(screen.getByText(/cannot tell which one/)).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Add variant" }));
  expect(screen.getByText(/3 searches/)).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Remove Variant 2" }));
  await user.click(screen.getByRole("button", { name: "Run experiment" }));
  await waitFor(() => expect(router.push).toHaveBeenCalledWith("/experiments/x1"));
  expect(calls.at(-1)!.body).toEqual({
    name: "Try lite",
    execution_id: "e1",
    relevant_urls: [],
    variants: [
      {
        name: "Variant 1",
        overrides: { query: null, parameters: { type: "lite", num_results: 5 } },
      },
    ],
  });
});

test("experiments: list, empty state and results", async () => {
  stubApi({ "GET /experiments": page() });
  const empty = render(<ExperimentsPage />);
  expect(await screen.findByText("No experiments yet")).toBeInTheDocument();
  empty.unmount();
  stubApi({ "GET /experiments": page(experiment), "GET /experiments/x1": experiment });
  const list = render(<ExperimentsPage />);
  expect(await screen.findByRole("link", { name: "Try lite" })).toBeInTheDocument();
  list.unmount();
  render(<ExperimentPage id="x1" />);
  const row = await screen.findByRole("row", { name: /^Lite type/ });
  expect(within(row).getByText("33%")).toBeInTheDocument();
  expect(within(row).getByText("50%")).toBeInTheDocument();
  expect(screen.getByText(/not better results/)).toBeInTheDocument();
});
