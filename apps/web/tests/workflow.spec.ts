import { expect, test } from "@playwright/test";

test("renders the complete LoopForge workbench navigation", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Turn corrections into a candidate/ })).toBeVisible();
  await expect(page.getByRole("link", { name: "Import traces", exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: /Review queue/ })).toBeVisible();
  await expect(page.getByRole("link", { name: /Datasets/ })).toBeVisible();
  await expect(page.getByRole("link", { name: /Candidates/ })).toBeVisible();
  await expect(page.getByRole("link", { name: /Provider keys/ })).toBeVisible();
});

test("compiles, trains, and evaluates through the mock provider", async ({ page, request }) => {
  const run = Date.now();
  const rows = Array.from({ length: 15 }, (_, index) => ({
    input: `E2E ${run} question ${index}`,
    output: `Bad answer ${index}`,
    feedback: "Incorrect",
    model: "mock-baseline",
  }));
  await request.post("http://localhost:8000/imports", { data: { rows } });
  const corrections = await request.get("http://localhost:8000/corrections?status=pending");
  for (const item of await corrections.json()) {
    if (item.input.startsWith(`E2E ${run}`)) {
      await request.patch(`http://localhost:8000/corrections/${item.id}`, {
        data: { action: "approve", corrected_output: `Correct ${item.input}`, tags: ["wrong_facts"] },
      });
    }
  }

  await page.goto("/datasets");
  await page.getByRole("button", { name: /Compile approved corrections/ }).click();
  await expect(page.getByText(/compiled/)).toBeVisible();
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: /Train candidate/ }).click();
  await expect(page.getByText(/queued/)).toBeVisible();

  const jobs = await request.get("http://localhost:8000/jobs");
  const [job] = await jobs.json();
  await page.goto(`/jobs/${job.id}`);
  await expect(page.getByRole("heading", { name: /loopforge\/mock-candidate/ })).toBeVisible();
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: /Run similarity eval/ }).click();
  await expect(page.getByRole("heading", { name: /needs more data/i })).toBeVisible();
});
