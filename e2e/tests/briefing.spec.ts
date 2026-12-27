import { test, expect } from "@playwright/test";
const scraper = `http://127.0.0.1:${process.env.E2E_SCRAPER_PORT || 18797}`;
const control = `http://127.0.0.1:${process.env.E2E_CONTROL_PORT || 18799}`;
const headline =
  "AI semiconductor research receives a major practical deployment guide";
test.beforeEach(async ({ request }) => {
  expect((await request.post(`${control}/reset`)).ok()).toBeTruthy();
  expect((await request.post(`${control}/seed-briefing`)).ok()).toBeTruthy();
});

test("daily entry groups reports, persists later and supports undo and reading", async ({
  page,
  request,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(`${scraper}/tracking`);
  await expect(
    page.getByRole("heading", { name: "今日待讀", exact: true }),
  ).toBeVisible();
  await expect(page.locator(".article")).toHaveCount(8);
  const card = page.locator(".article").filter({ hasText: headline });
  await expect(card).toContainText("合併 2 篇相近報導");
  await card.locator("summary").click();
  await expect(card.locator(".reports a")).toHaveCount(2);
  await card.getByRole("button", { name: "稍後看", exact: true }).click();
  await expect(card).toHaveCount(0);
  await page.reload();
  await page.getByRole("tab", { name: "稍後閱讀" }).click();
  await expect(card).toHaveCount(1);
  await expect(
    page.locator(".article").filter({ hasText: "Saved from last month" }),
  ).toBeVisible();
  await card.getByRole("button", { name: "略過", exact: true }).click();
  await expect(card).toHaveCount(0);
  await page.locator("#undoAction").click();
  await expect(card).toHaveCount(1);
  await card.getByRole("button", { name: "閱讀", exact: true }).click();
  await expect(page).toHaveURL(/event=brief-/);
  const states = await (await request.get(`${scraper}/api/reading`)).json();
  expect(states["brief-0"].read).toBe(true);
  expect(states["brief-1"].read).toBe(true);
  expect(errors).toEqual([]);
});

test("feedback previews before confirmation, saves topics, and scopes exclusions", async ({
  page,
  request,
}) => {
  await page.goto(`${scraper}/tracking`);
  const card = page.locator(".article").filter({ hasText: headline });
  await card.getByRole("button", { name: "追蹤這個主題" }).click();
  await page.locator("#feedbackKeyword").fill("AI");
  await expect(page.locator("#confirmFeedback")).toBeDisabled();
  await page.locator("#previewFeedback").click();
  await expect(page.locator("#feedbackPreview")).toContainText("提高");
  expect(
    (await (await request.get(`${scraper}/api/briefing`)).json()).preferences
      .topics,
  ).not.toContain("AI");
  await page.locator("#confirmFeedback").click();
  await expect(page.locator("#feedbackDialog")).not.toBeVisible();
  await page.reload();
  await expect(page.locator("#topicChips")).toContainText("AI");
  await expect(page.locator("#dailyProgress")).toContainText("固定清單");
  await card.getByRole("button", { name: "這類少一點" }).click();
  await page.locator("#feedbackKeyword").fill("AI");
  await page.locator("#previewFeedback").click();
  await expect(page.locator("#feedbackPreview")).toContainText(
    "文章仍可在近期未讀查看",
  );
  await page.locator("#confirmFeedback").click();
  await expect(page.locator("#feedbackDialog")).not.toBeVisible();
  await page.getByRole("tab", { name: "近期未讀" }).click();
  await expect(card).toBeVisible();
  await card.getByRole("button", { name: "這類少一點" }).click();
  await page.locator("#feedbackAction").selectOption("exclude");
  const sourceId = await page
    .locator("#feedbackSource option")
    .filter({ hasText: "Fixture AI" })
    .getAttribute("value");
  await page.locator("#feedbackSource").selectOption(sourceId!);
  await page.locator("#feedbackKeyword").fill("semiconductor");
  await page.locator("#previewFeedback").click();
  await expect(page.locator("#feedbackPreview")).toContainText(
    "已保存文章不會刪除",
  );
  await page.locator("#confirmFeedback").click();
  await expect(page.locator("#feedbackDialog")).not.toBeVisible();
  await expect(card).toBeVisible();
  const rows = (await (await request.get(`${scraper}/api/tracking`)).json())
    .sources;
  expect(rows.find((r: any) => r.id === sourceId).exclude_keywords).toContain(
    "semiconductor",
  );
  expect(
    rows.find((r: any) => r.name === "Fixture Finance").exclude_keywords || [],
  ).not.toContain("semiconductor");
});

test("mobile groups, project opt-in and navigation remain usable", async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 844 });
  await page.goto(`${scraper}/tracking`);
  await expect(page.locator(".article")).toHaveCount(8);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
  await page.getByRole("tab", { name: "近期未讀" }).click();
  await expect(
    page.locator(".article").filter({ hasText: "Fixture Engine version 2" }),
  ).toHaveCount(0);
  await page.locator("#includeProjects").check();
  await expect(
    page.locator(".article").filter({ hasText: "Fixture Engine version 2" }),
  ).toBeVisible();
  await page.locator("#interestGroup").selectOption("開源專案");
  await expect(page.locator(".article")).toHaveCount(1);
  await page.reload();
  await expect(page.locator("#interestGroup")).toHaveValue("開源專案");
  await expect(page.locator(".article")).toHaveCount(1);
  await page.getByRole("link", { name: "管理來源", exact: true }).click();
  await expect(page).toHaveURL(/tracking\/sources/);
  await expect(
    page.getByRole("heading", { name: "管理追蹤來源" }),
  ).toBeVisible();
});

test("specific interests preview, persist and explain relevance without changing today", async ({
  page,
  request,
}) => {
  await page.goto(`${scraper}/tracking`);
  await expect(page.locator(".article")).toHaveCount(8);
  const before = (
    await (await request.get(`${scraper}/api/briefing`)).json()
  ).items.map((i: any) => i.uid);
  await page.locator("#addInterest").click();
  await page
    .locator("#interestPresets")
    .getByRole("button", { name: "台灣半導體動態" })
    .click();
  await expect(page.locator("#saveInterest")).toBeDisabled();
  await page.locator("#previewInterest").click();
  await expect(page.locator("#interestPreview")).toContainText("2 篇符合");
  await page.locator("#saveInterest").click();
  await expect(page.locator("#interestDialog")).not.toBeVisible();
  await page.reload();
  await expect(page.locator("#interestCards")).toContainText("台灣半導體動態");
  expect(
    (await (await request.get(`${scraper}/api/briefing`)).json()).items.map(
      (i: any) => i.uid,
    ),
  ).toEqual(before);
  await page.getByRole("tab", { name: "近期未讀" }).click();
  await expect(
    page.locator(".article").filter({ hasText: headline }),
  ).toContainText("符合「台灣半導體動態」");
  page.once("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "移除興趣 台灣半導體動態" }).click();
  await expect(page.locator("#interestCards")).not.toContainText(
    "台灣半導體動態",
  );
});

test("Chinese notes cite supplied content and survive reload", async ({
  page,
}) => {
  await page.goto(`${scraper}/tracking`);
  const card = page.locator(".article").filter({ hasText: headline });
  await expect(card.locator(".chinese-note")).toContainText(
    "這篇文章整理了實用的產業背景。",
  );
  await card.locator(".chinese-note summary").click();
  await expect(card.locator("blockquote")).toContainText(
    "Useful background for readers.",
  );
  await page.reload();
  await expect(card.locator(".chinese-note")).toContainText(
    "這篇文章整理了實用的產業背景。",
  );
});

test("daily completion is finite and does not refill when revisiting", async ({
  page,
  request,
}) => {
  await page.goto(`${scraper}/tracking`);
  await expect(page.locator(".article")).toHaveCount(8);
  const cards = (await (await request.get(`${scraper}/api/briefing`)).json())
    .items;
  expect(
    (
      await request.post(`${scraper}/api/briefing/state`, {
        data: { action: "read", uids: cards.flatMap((c: any) => c.uids) },
      })
    ).ok(),
  ).toBeTruthy();
  await page.reload();
  await expect(page.getByRole("heading", { name: "今天完成了" })).toBeVisible();
  await expect(page.locator("#dailyProgress")).toContainText("已讀 8／8");
  await page.getByRole("tab", { name: "近期未讀" }).click();
  await expect(page.locator(".article").first()).toBeVisible();
  await page.getByRole("tab", { name: "每日精選" }).click();
  await expect(page.locator(".article")).toHaveCount(0);
});

test("weekly plans, personal notes and stale saved review persist on mobile", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`${scraper}/tracking?view=later`);
  const old = page
    .locator(".article")
    .filter({ hasText: "Saved from last month" });
  await old.getByRole("button", { name: "寫筆記", exact: true }).click();
  await page.locator("#planNote").fill("用來改善我的 STT\n保留這個實作方向。");
  await page.locator("#planWeek").check();
  await page.locator("#savePlan").click();
  await expect(page.locator("#planDialog")).not.toBeVisible();
  await page.locator("#savedFilter").selectOption("week");
  await expect(old).toBeVisible();
  await expect(old).toContainText("本週想讀");
  await page.reload();
  await expect(page.locator("#savedFilter")).toHaveValue("week");
  await expect(old).toContainText("用來改善我的 STT");
  await old.getByRole("button", { name: "取消稍後", exact: true }).click();
  await expect(old).toHaveCount(0);
  await page.locator("#savedFilter").selectOption("notes");
  await expect(old).toContainText("用來改善我的 STT");
  await old.getByRole("button", { name: "繼續保留", exact: true }).click();
  await page.locator("#savedFilter").selectOption("stale");
  await expect(old).toHaveCount(0);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
});

test("failed Chinese notes retain reading controls and explain retry cooldown", async ({
  page,
}) => {
  await page.route("**/api/briefing/summaries", (route) =>
    route.fulfill({
      json: {
        notes: {
          "brief-0": {
            status: "error",
            error: "中文重點暫時無法產生，可先閱讀來源內容。",
            can_retry: false,
            retry_after: new Date(Date.now() + 86400000).toISOString(),
          },
        },
      },
    }),
  );
  await page.goto(`${scraper}/tracking`);
  const card = page.locator(".article").filter({ hasText: headline });
  await expect(card.locator(".chinese-note")).toContainText("本輪已嘗試 3 次");
  await expect(card.locator(".chinese-note")).toContainText("台北時間");
  await expect(card.getByRole("button", { name: "重試中文重點" })).toHaveCount(
    0,
  );
  await expect(
    card.getByRole("button", { name: "閱讀", exact: true }),
  ).toBeVisible();
  await expect(card).toContainText("原文摘錄");
});
