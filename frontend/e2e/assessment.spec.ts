import { expect, test } from "@playwright/test";
import { zipSync } from "fflate";
import { readFileSync, readdirSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../..", import.meta.url));
const token = process.env.TUTUSEC_ACCESS_TOKEN ?? /^TUTUSEC_ACCESS_TOKEN=(.+)$/m.exec(readFileSync(join(root, ".env"), "utf8"))![1].trim();
const sample = (name: string) => {
  const dir = join(root, "samples", name);
  const files = Object.fromEntries(readdirSync(dir, { recursive: true, withFileTypes: true }).filter((e) => e.isFile()).map((e) => { const p = join(e.parentPath, e.name); return [relative(dir, p), new Uint8Array(readFileSync(p))]; }));
  return { name: `${name}.zip`, mimeType: "application/zip", buffer: Buffer.from(zipSync(files)) };
};

test("upload, scan, report, fix and verify", async ({ page }) => {
  const name = `E2E ${Date.now()}`;
  await page.goto("/app");
  await page.getByLabel("Access token").fill(token);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("navigation", { name: "Workspace" }).getByRole("link", { name: "New assessment" }).click();

  await page.getByLabel("Application file").setInputFiles({ name: "bad.zip", mimeType: "application/zip", buffer: Buffer.from("not a zip") });
  await expect(page.getByRole("alert")).toContainText("do not match");

  await page.goto("/app/applications");
  await page.getByRole("button", { name: "Add application" }).first().click();
  await page.getByLabel("Name").fill(name);
  await page.getByRole("dialog").getByRole("button", { name: "Add application" }).click();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  await page.getByLabel("Application file").setInputFiles(sample("demo-shop"));
  await page.getByRole("link", { name: "Test this version" }).click();
  await expect(page.getByText("package-lock.json")).toBeVisible();
  for (const c of ["Security assessment", "API security testing"]) await page.getByRole("checkbox", { name: c }).click();
  await page.getByRole("button", { name: "Start assessment" }).click();

  await expect(page.getByRole("status").getByText(/^Completed/)).toBeVisible({ timeout: 180_000 });
  await expect(page.getByRole("link", { name: /Database query built from user input/ })).toBeVisible();
  await page.getByRole("button", { name: "View screenshot" }).first().click();
  await expect(page.getByRole("dialog").getByRole("img")).toBeVisible();
  await page.keyboard.press("Escape");
  const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Download report" }).click()]);
  expect(download.suggestedFilename()).toMatch(/^tutusec-e2e-.*\.pdf$/);
  expect(readFileSync((await download.path())!).subarray(0, 5).toString()).toBe("%PDF-");

  await page.getByRole("link", { name: "Application details" }).click();
  await page.getByLabel("Application file").setInputFiles(sample("demo-shop-fixed"));
  await expect(page.getByText("demo-shop-fixed.zip")).toBeVisible();
  await page.getByRole("link", { name: "View findings" }).click();
  await page.getByRole("link", { name: /Database query built from user input/ }).click();
  await page.getByRole("button", { name: "Retest" }).click();
  await expect(page.getByRole("status").getByText(/^Completed/)).toBeVisible({ timeout: 120_000 });
  await page.getByRole("link", { name: "View the finding" }).click();
  await expect(page.getByText("The same check ran again and no longer detects this")).toBeVisible();
  await expect(page.getByText("Fixed").first()).toBeVisible();

  await page.getByLabel("Search all findings").fill("Database query built");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/vulnerabilities\?status=all&q=Database/);
  for (const width of [1024, 1190, 1280, 1440]) {
    await page.setViewportSize({ width, height: 800 });
    const row = page.getByRole("link", { name: /Database query built from user input/ }).first();
    await expect(row).toBeVisible();
    expect(await page.evaluate(() => [...document.querySelectorAll("main, main div:has(> table)")].every((e) => e.scrollWidth <= e.clientWidth)), `nothing is cut off at ${width}px`).toBe(true);
  }
  await page.getByRole("link", { name: /Database query built from user input/ }).first().click();
  await page.getByRole("link", { name, exact: true }).click();
  await page.getByRole("button", { name: "Remove", exact: true }).click();
  await page.getByRole("button", { name: "Remove application" }).click();
  await expect(page).toHaveURL(/\/app\/applications$/);
  await expect(page.getByRole("heading", { name })).toHaveCount(0);
});
