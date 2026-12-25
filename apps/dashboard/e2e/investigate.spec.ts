import { execFileSync } from "node:child_process";
import path from "node:path";
import { expect, type Page, test } from "@playwright/test";
import { API_PORT } from "../playwright.config";

const root = path.resolve(__dirname, "../../..");

/** Run the example agent on the mock web as it was on ``date``. */
function runAgent(date: string) {
  execFileSync(
    "uv",
    ["run", "--no-sync", "python", "examples/research-agent/agent.py", "--api", "--world-date", date],
    { cwd: root, env: { ...process.env, SEARCHTRACE_API_URL: `http://127.0.0.1:${API_PORT}` } },
  );
}

async function shot(page: Page, name: string) {
  if (process.env.E2E_SHOTS) {
    await page.screenshot({ path: path.join(process.env.E2E_SHOTS, `${name}.png`), fullPage: true });
  }
}

test("from captured runs to an investigation", async ({ page }) => {
  const problems: string[] = [];
  page.on("pageerror", (error) => problems.push(error.message));
  page.on("console", (message) => message.type() === "error" && problems.push(message.text()));

  const home = await page.goto("/");
  expect(home?.headers()["x-frame-options"]).toBe("DENY");
  await expect(page.getByText("No searches captured yet")).toBeVisible();

  runAgent("2026-06-01");
  runAgent("2026-12-01");

  await page.reload();
  await expect(page.getByRole("link", { name: /^Executions\s*2$/ })).toBeVisible();
  await shot(page, "overview");

  await page.getByRole("link", { name: "Sessions" }).click();
  await page.getByRole("link", { name: "Library migration research" }).first().click();
  await expect(page.getByRole("list", { name: "Execution timeline" })).toBeVisible();
  await shot(page, "session");

  await page.getByRole("navigation").getByRole("link", { name: "Executions" }).click();
  await expect(page.getByRole("checkbox")).toHaveCount(2);
  await page.getByRole("checkbox").nth(0).click();
  await page.getByRole("checkbox").nth(1).click();
  await shot(page, "executions");
  await page.getByRole("button", { name: "Compare" }).click();
  await expect(page.getByText("Identical")).toBeVisible();
  await expect(page.getByRole("row", { name: /releases\/tag\/v2.0.0.*Dropped/ })).toBeVisible();
  await expect(page.getByRole("row", { name: /migration\/v2.*Changed/ }).first()).toBeVisible();
  await shot(page, "compare");

  await page.getByLabel("What went wrong").selectOption("Missing source");
  await page.getByLabel(/Description/).fill("The release notes are missing.");
  await page.getByRole("button", { name: "Create investigation" }).click();
  await expect(page.getByText("Possible contributing factors")).toBeVisible();
  await shot(page, "investigation");

  const evidence = page.getByRole("link", { name: /Baseline result: rank = 3/ }).first();
  await evidence.click();
  await page.waitForURL(/\/executions\/.+#/);
  const target = page.locator(`[id="${new URL(page.url()).hash.slice(1)}"]`);
  await expect(target).toContainText("releases/tag/v2.0.0");
  await expect(target).toBeInViewport();

  // Turn it into a regression test, see it fail, then verify a fix.
  await page.goBack();
  await page.getByRole("link", { name: "Convert to regression test" }).click();
  await page.getByLabel(/Expected sources/).fill("https://docs.lumen.example/migration/v2");
  await page.getByLabel("Domains that must not appear").fill("aggregator.example");
  await page.getByRole("button", { name: "Save regression test" }).click();
  await expect(page.getByText("Never run")).toBeVisible();
  await page.getByRole("button", { name: "Run again" }).click();
  await expect(page.getByText("1 of 2 checks failed.")).toBeVisible();
  await page.getByText("Try a fix without changing the case").click();
  await page.getByLabel("Exclude domains").fill("aggregator.example");
  await page.getByRole("button", { name: "Run with changes" }).click();
  await expect(page.getByText("2 checks passed.")).toBeVisible();
  await shot(page, "case");

  await page.getByRole("link", { name: "View execution" }).click();
  await page.getByRole("link", { name: "Experiment", exact: true }).click();
  await page.getByLabel("Name", { exact: true }).fill("Search type");
  await page.getByLabel("Search type").selectOption("lite");
  await page.getByLabel(/Relevant sources/).fill("https://docs.lumen.example/migration/v2");
  await shot(page, "new-experiment");
  await page.getByRole("button", { name: "Run experiment" }).click();
  await expect(page.getByRole("row", { name: /Variant 1 type Success/ })).toBeVisible();
  await shot(page, "experiment");

  await page.goto("/");
  await expect(page.getByText("With changes: 2 checks passed.")).toBeVisible();
  await shot(page, "overview-full");

  await page.goto("/settings");
  await expect(page.getByText("Not configured")).toBeVisible();
  await page.setViewportSize({ width: 390, height: 800 });
  await page.goto("/executions");
  await expect(page.getByRole("checkbox").first()).toBeVisible();
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBe(0);
  await shot(page, "mobile");

  expect(problems).toEqual([]);
});
