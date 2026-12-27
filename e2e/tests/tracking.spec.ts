import { test, expect, type Locator, type Page } from "@playwright/test";
const scraper = `http://127.0.0.1:${process.env.E2E_SCRAPER_PORT || 18797}`;
const control = `http://127.0.0.1:${process.env.E2E_CONTROL_PORT || 18799}`;
async function dragBetween(page: Page, source: Locator, target: Locator) {
  await source.scrollIntoViewIfNeeded();
  await target.scrollIntoViewIfNeeded();
  const start = (await source.boundingBox())!;
  const end = (await target.boundingBox())!;
  await page.mouse.move(start.x + start.width / 2, start.y + start.height / 2);
  await page.mouse.down();
  await page.mouse.move(end.x + end.width / 2, end.y + end.height / 2, { steps: 10 });
  await page.mouse.move(end.x + end.width / 2 + 1, end.y + end.height / 2);
  await page.mouse.up();
}
test.beforeEach(async ({ request }) => {
  expect((await request.post(`${control}/reset`)).ok()).toBeTruthy();
});

test("add, reload, edit, pause and remove persistent subscriptions", async ({
  page,
  request,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(`${scraper}/tracking/sources`);
  await page.locator("#addButton").click();
  await page.locator("#saveButton").click();
  await expect(page.locator("#formError")).toContainText("請先貼上");
  await page.locator("#sourceUrl").fill("https://tracking.example/home");
  await page.locator("#saveButton").click();
  await expect(page.locator("#candidateList")).toBeVisible();
  await page.locator("#saveButton").click();
  await expect(page.locator("#sourcePreview")).toContainText("Newest story");
  await page.locator("#sourceName").fill("我的財經網站");
  await page.locator("#saveButton").click();
  await expect(page.locator("#sourceDialog")).not.toBeVisible();
  await page.reload();
  await page.locator("#sourceSearch").fill("我的財經網站");
  let card = page.locator(".source-card").filter({ hasText: "我的財經網站" });
  await expect(card).toHaveCount(1);
  await card.getByRole("button", { name: "編輯", exact: true }).click();
  await expect(page.locator("#sourceDialog")).toBeVisible();
  await page.locator("#sourceName").fill("改名網站");
  await page.locator("#sourceCategory").selectOption("tech");
  await page.locator("#saveButton").click();
  await expect(page.locator("#sourceDialog")).not.toBeVisible();
  await page.locator("#sourceSearch").fill("改名網站");
  card = page.locator(".source-card").filter({ hasText: "改名網站" });
  await card.locator(".card-menu > summary").click();
  await card.getByRole("button", { name: "暫停追蹤", exact: true }).click();
  await expect(card.locator(".source-meta")).toContainText("已暫停");
  await page.reload();
  await page.locator("#sourceSearch").fill("改名網站");
  await expect(card.locator(".source-meta")).toContainText("已暫停");
  const rows = (await (await request.get(`${scraper}/api/tracking`)).json())
    .sources;
  const source = rows.find((s: any) => s.name === "改名網站");
  expect(source.source).toBe("news");
  expect(source.enabled).toBe(false);
  await card.locator(".card-menu > summary").click();
  await card.getByRole("button", { name: "移除追蹤" }).click();
  await expect(page.locator("#removeDialog")).toContainText("收藏會保留");
  await page.locator("#confirmRemove").click();
  await expect(card).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("mobile: YouTube, podcast, webpage discovery and validation", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`${scraper}/tracking/sources`);
  for (const [url, name, kind] of [
    ["@trackingfixture", "我的頻道", "youtube"],
    ["https://tracking.example/podcast", "我的節目", "podcast"],
    ["https://tracking.example/page", "我的網頁", "webpage"],
  ]) {
    await page.locator("#addButton").click();
    await page.locator("#sourceUrl").fill(url);
    await page.locator("#saveButton").click();
    await expect(page.locator("#detailsStep")).toBeVisible();
    await page.locator("#sourceName").fill(name);
    await page.locator("#saveButton").click();
    await expect(page.locator("#sourceDialog")).not.toBeVisible();
    await page.locator("#sourceSearch").fill(name);
    await page.locator("#kindFilter").selectOption(kind);
    await expect(page.locator(".source-card")).toHaveCount(1);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
    await page.locator("#sourceSearch").fill("");
    await page.locator("#kindFilter").selectOption("all");
  }
  await page.locator("#addButton").click();
  await page.locator("#sourceUrl").fill("http://127.0.0.1/");
  await page.locator("#saveButton").click();
  await expect(page.locator("#formError")).toContainText("公開網站");
  await page.locator("#sourceUrl").fill("@trackingfixture");
  await page.locator("#saveButton").click();
  await expect(page.locator("#detailsStep")).toBeVisible();
  await page.locator("#saveButton").click();
  await expect(page.locator("#formError")).toContainText("已在追蹤清單");
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
  await page.screenshot({
    path: "test-results/tracking-mobile.png",
    fullPage: true,
  });
});

test("refresh, health, reading links, groups pins and keyword preview use real collection", async ({
  page,
  request,
}) => {
  const created = await request.post(`${scraper}/api/tracking`, {
    data: {
      kind: "rss",
      source: "news",
      name: "我的 AI 清單",
      url: "https://tracking.example/feed",
      lang: "en",
      enabled: true,
      schedule_hours: 0,
    },
  });
  expect(created.status()).toBe(201);
  const source = await created.json();
  await page.goto(`${scraper}/tracking/sources`);
  await page.locator("#sourceSearch").fill("我的 AI 清單");
  let card = page.locator(".source-card").filter({ hasText: "我的 AI 清單" });
  await card.getByRole("button", { name: "立即更新", exact: true }).click();
  await expect
    .poll(async () => {
      const rows = (await (await request.get(`${scraper}/api/tracking`)).json())
        .sources;
      return rows.find((r: any) => r.id === source.id).runtime.status;
    })
    .toBe("success");
  await page.reload();
  await page.locator("#sourceSearch").fill("我的 AI 清單");
  await expect(card).toContainText("上次新增 1 篇");
  await expect(card.getByRole("link", { name: "Newest story" })).toBeHidden();
  await card.getByText("來源詳情", { exact: true }).click();
  await expect(
    card.getByRole("link", { name: "Newest story", exact: true }),
  ).toBeVisible();
  await card.getByRole("button", { name: "查看全部", exact: true }).click();
  await expect(page.locator("#contentDialog")).toContainText("Newest story");
  await page.locator("#closeContent").click();
  const link = card.getByRole("link", { name: "Newest story", exact: true });
  await link.click();
  await expect(
    page.locator("[data-reading-uid]").filter({ hasText: "Newest story" }),
  ).toBeVisible();
  await page.goto(`${scraper}/tracking/sources`);
  await page.locator("#sourceSearch").fill("我的 AI 清單");
  await page.getByRole("button", { name: "＋ 新增主分類" }).click();
  await page.locator("#categoryName").fill("AI 實作");
  await page.locator("#saveCategory").click();
  await expect(page.locator("#categoryDialog")).not.toBeVisible();
  const root = page.locator(".category-group").filter({ hasText: "AI 實作" });
  await root.locator('summary[aria-label="分類操作 AI 實作"]').click();
  await root.getByRole("button", { name: "＋ 子分類" }).click();
  await page.locator("#categoryName").fill("模型推論");
  await page.locator("#saveCategory").click();
  await expect(page.locator("#categoryDialog")).not.toBeVisible();
  await card.getByRole("button", { name: "編輯", exact: true }).click();
  await page.locator("#sourceGroup").selectOption({ label: "AI 實作 / 模型推論" });
  await page.locator("#sourcePinned").check();
  await page.locator("#sourceSchedule").selectOption("6");
  await page.locator("#includeKeywords").fill("Newest");
  await page.locator("#excludeKeywords").fill("story");
  await page.locator("#previewFilters").click();
  await expect(page.locator("#filterPreview")).toContainText("保留 0 篇");
  await page.locator("#excludeKeywords").fill("廣告");
  await page.locator("#previewFilters").click();
  await expect(page.locator("#filterPreview")).toContainText("保留 1 篇");
  await page.locator("#saveButton").click();
  await expect(page.locator("#sourceDialog")).not.toBeVisible();
  await page.reload();
  await root.getByRole("button", { name: "模型推論 · 1", exact: true }).click();
  await expect(card).toContainText("★ 置頂");
  await expect(card).toContainText("每 6 小時");
  await card.getByRole("button", { name: "立即更新", exact: true }).click();
  await expect
    .poll(async () => {
      const r = (
        await (await request.get(`${scraper}/api/tracking`)).json()
      ).sources.find((r: any) => r.id === source.id);
      return [r.runtime.status, r.runtime.new_count];
    })
    .toEqual(["success", 0]);
  await page.reload();
  await page.locator("#sourceSearch").fill("我的 AI 清單");
  await expect(card).toContainText("上次新增 0 篇");
  await root.locator('summary[aria-label="分類操作 模型推論"]').click();
  await root.getByRole("button", { name: "重新命名 模型推論" }).click();
  await page.locator("#categoryName").fill("推論部署");
  await page.locator("#saveCategory").click();
  await expect(root.getByRole("button", {name: /推論部署 · 1/})).toBeVisible();
  await root.locator('summary[aria-label="分類操作 AI 實作"]').click();
  await root.getByRole("button", { name: "＋ 子分類" }).click();
  await page.locator("#categoryName").fill("評估");
  await page.locator("#saveCategory").click();
  const target = root.locator(".category-row").filter({ has: page.getByRole("button", { name: "評估 · 0" }) });
  await expect(target).toBeVisible();
  await dragBetween(page, card.getByRole("heading", { name: "我的 AI 清單" }), target);
  await expect(root.getByRole("button", { name: "評估 · 1" })).toBeVisible();

  await page.goto(scraper);
  await expect(page.getByRole("link", { name: "閱讀來源編輯" })).toHaveAttribute("href", "/tracking/sources");
  await page.locator("#feed-list").getByRole("button", { name: "評估", exact: true }).click();
  const article = page.locator("[data-reading-uid]").filter({ hasText: "Newest story" });
  await expect(article).toBeVisible();
  await dragBetween(page, article.getByRole("button", { name: "移動分類" }),
    page.locator("#feed-list").getByRole("button", { name: "推論部署", exact: true }),
  );
  await expect(page.locator("#feed-header h2")).toHaveText("AI 實作 / 推論部署");
  await expect(article).toBeVisible();
  await page.locator("#feed-list").getByRole("button", { name: "評估", exact: true }).click();
  await expect(article).toHaveCount(0);

  await page.getByRole("link", { name: "閱讀來源編輯" }).click();
  await page.locator('summary[aria-label="分類操作 AI 實作"]').click();
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "刪除分類 AI 實作", exact: true }).click();
  await expect(page.locator("#categoryTree")).not.toContainText("AI 實作");
  const remaining = (await (await request.get(`${scraper}/api/tracking`)).json()).sources;
  expect(remaining.find((row: any) => row.id === source.id).category_id).toBeNull();
  await page.goto(scraper);
  await expect(article).toBeVisible();

});

test("source failures appear in needs-attention view and paused sources cannot collect", async ({
  page,
  request,
}) => {
  const created = await request.post(`${scraper}/api/tracking`, {
    data: {
      kind: "rss",
      source: "news",
      name: "故障來源",
      url: "https://tracking.example/broken",
      lang: "en",
      enabled: true,
    },
  });
  const source = await created.json();
  await page.goto(`${scraper}/tracking/sources`);
  await page.locator("#sourceSearch").fill("故障來源");
  const card = page.locator(".source-card").filter({ hasText: "故障來源" });
  await card.getByRole("button", { name: "立即更新", exact: true }).click();
  await expect
    .poll(async () => {
      const r = (
        await (await request.get(`${scraper}/api/tracking`)).json()
      ).sources.find((r: any) => r.id === source.id);
      return r.runtime.status;
    })
    .toBe("error");
  await page.reload();
  await page.locator('[data-view="issues"]').click();
  await expect(card).toContainText("來源目前無法讀取");
  await card.locator(".card-menu > summary").click();
  await card.getByRole("button", { name: "暫停追蹤", exact: true }).click();
  await page.locator('[data-view="paused"]').click();
  await expect(
    card.getByRole("button", { name: "立即更新", exact: true }),
  ).toBeDisabled();
  expect(
    (
      await request.post(`${scraper}/api/tracking/${source.id}/collect`)
    ).status(),
  ).toBe(409);
});

test("collect today places new entries under their source category", async ({ page, request }) => {
  const existing = (await (await request.get(`${scraper}/api/tracking`)).json()).sources;
  for (const row of existing.filter((source: any) => source.enabled)) {
    expect((await request.patch(`${scraper}/api/tracking/${row.id}`, {
      data: {revision: row.revision, enabled: false},
    })).ok()).toBeTruthy();
  }
  const root = await (await request.post(`${scraper}/api/reading-categories`, {
    data: {name: "自動歸類"},
  })).json();
  const child = await (await request.post(`${scraper}/api/reading-categories`, {
    data: {name: "技術文章", parent_id: root.id},
  })).json();
  const response = await request.post(`${scraper}/api/tracking`, {
    data: {kind: "rss", source: "news", name: "自動收集", url: "https://tracking.example/feed",
      category_id: child.id, schedule_hours: 0},
  });
  expect(response.status()).toBe(201);
  await page.goto(scraper);
  await page.locator("#feed-list").getByRole("button", {name: "技術文章", exact: true}).click();
  await expect(page.locator("#feed-header h2")).toHaveText("自動歸類 / 技術文章");
  const item = page.locator("[data-reading-uid]").filter({hasText: "Newest story"});
  await expect(item).toHaveCount(0);
  await page.locator("#run-today-btn").click();
  await expect(item).toBeVisible();
  await expect(page.locator("#feed-header h2")).toHaveText("自動歸類 / 技術文章");
});
