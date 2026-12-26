import { expect, test } from "@playwright/test";

test("landing page fits the screen and its links work", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Test deeper.");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole("link", { name: "Explore demo" }).click();
  await expect(page.locator("#demo")).toBeInViewport();
  for (const [link, heading] of [["Documentation", "Documentation"], ["Security and privacy notice", "Security and privacy notice"]]) {
    await page.goto("/");
    await page.getByRole("contentinfo").getByRole("link", { name: link }).click();
    await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
  }
  expect(errors).toEqual([]);
});

test("without a backend the site says so and scans nothing", async ({ page }) => {
  await page.route("**/api/**", (r) => r.abort());
  await page.goto("/app");
  await expect(page.getByRole("heading", { name: "Connect a backend to start testing" })).toBeVisible();
  await page.getByRole("link", { name: "Explore the demo instead" }).click();
  await expect(page.locator("#demo")).toBeInViewport();
});

test("the demo recording plays, pauses and respects reduced motion", async ({ page }) => {
  await page.goto("/#demo");
  const video = page.locator("video");
  const paused = () => video.evaluate((v: HTMLVideoElement) => v.paused);
  test.skip(!(await video.evaluate((v: HTMLVideoElement) => v.canPlayType("video/mp4; codecs=avc1.640028"))), "This browser cannot decode H.264");
  await video.scrollIntoViewIfNeeded();
  await expect.poll(() => video.evaluate((v: HTMLVideoElement) => v.currentTime)).toBeGreaterThan(0.2);
  await page.getByRole("button", { name: "Pause demonstration" }).click();
  expect(await paused()).toBe(true);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.reload();
  await video.scrollIntoViewIfNeeded();
  await page.waitForTimeout(600);
  expect(await paused()).toBe(true);
});

test("the footer credits the author and its profile links open in a new tab", async ({ page, context }) => {
  await context.route(/linkedin\.com|github\.com|x\.com/, (r) => r.fulfill({ body: "ok" })); // answered locally, so the test needs no internet access
  await page.goto("/");
  const footer = page.getByRole("contentinfo");
  await expect(footer.getByText("Built by Kolawole Ogundana")).toBeVisible();
  for (const [name, url] of [["LinkedIn", "https://www.linkedin.com/in/ganiyusortput/"], ["GitHub", "https://github.com/sortlight"], ["X", "https://x.com/sortsec"]]) {
    const link = footer.getByRole("link", { name: `Kolawole Ogundana on ${name}, opens in a new tab` });
    await expect(link.locator("svg")).toBeVisible();
    const box = (await link.boundingBox())!;
    expect(box.height).toBeGreaterThanOrEqual(44);
    expect(box.x + box.width).toBeLessThanOrEqual(page.viewportSize()!.width);
    const [tab] = await Promise.all([context.waitForEvent("page"), link.click()]);
    expect(tab.url()).toBe(url);
    expect(await tab.evaluate(() => opener)).toBeNull();
    await tab.close();
  }
  for (const width of [320, 768, 1024]) {
    await page.setViewportSize({ width, height: 800 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `fits ${width}px`).toBe(true);
  }
});

test("the workspace needs the access token", async ({ page }) => {
  await page.goto("/app/settings");
  await page.getByLabel("Access token").fill("definitely-wrong");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toContainText("not correct");
});
