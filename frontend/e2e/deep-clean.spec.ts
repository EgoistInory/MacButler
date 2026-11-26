import { test, expect } from "@playwright/test";
import { mkdir } from "node:fs/promises";

const evidence =
  process.env.MACBUTLER_QA_DIR || "/private/tmp/macbutler-acceptance";

test("deep cleaner, permanent delete, system insights, theme switch and command palette work cleanly", async ({
  page,
  request,
}, testInfo) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error" || message.type() === "warning")
      errors.push(message.text());
  });
  await mkdir(evidence, { recursive: true });
  const screenshot = (name: string) =>
    page.screenshot({
      path: `${evidence}/${testInfo.project.name}-${name}.png`,
      fullPage: true,
      animations: "disabled",
    });

  const noOverflow = async () => {
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBe(true);
    await expect(page.locator("vite-error-overlay")).toHaveCount(0);
  };

  await page.goto("/");
  await expect(page.getByText("空间大户透视（只读排行）")).toBeVisible();
  await noOverflow();
  await screenshot("dashboard-dark");

  await page.getByRole("button", { name: "深度清理", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "深度清理", exact: true }),
  ).toBeVisible();
  await expect(page.getByText("已保护最新")).toBeVisible();
  await noOverflow();
  await screenshot("deep-dark");

  // 1. One-click select safe items and complete default trash cleanup
  await page.getByRole("button", { name: "全选安全项", exact: true }).click();
  await page.getByRole("button", { name: "预览清理", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await expect(
    dialog.getByRole("heading", { name: "清理预览", exact: true }),
  ).toBeVisible();
  await dialog
    .getByRole("checkbox", { name: "我已核对路径，确认移入废纸篓", exact: true })
    .check();
  await dialog.getByRole("button", { name: "移入废纸篓", exact: true }).click();
  await expect(
    dialog.getByRole("heading", { name: "处理结果", exact: true }),
  ).toBeVisible();
  await dialog.getByRole("button", { name: "完成", exact: true }).click();

  const afterSafe = await (await request.get("/api/deep/scan")).json();
  expect(afterSafe.safe_reclaimable_bytes).toBe(0);

  // 2. Test direct permanent delete option on a remaining caution item
  await page
    .getByRole("checkbox", { name: "选择 sample-project/node_modules", exact: true })
    .check();
  await page.getByRole("button", { name: "预览清理", exact: true }).click();
  await dialog
    .getByRole("button", { name: "永久删除（跳过废纸篓）", exact: true })
    .click();
  await expect(
    dialog.getByText(/警告：永久删除将跳过废纸篓直接销毁文件/),
  ).toBeVisible();
  await expect(
    dialog.getByRole("button", { name: "永久删除", exact: true }),
  ).toBeDisabled();
  if (testInfo.project.name === "desktop") {
    await screenshot("permanent-preview");
  }
  await dialog
    .getByRole("checkbox", {
      name: "我已核对路径，确认永久删除（跳过废纸篓，不可恢复）",
      exact: true,
    })
    .check();
  await dialog.getByRole("button", { name: "永久删除", exact: true }).click();
  await expect(dialog.getByText(/已永久删除 1 项/)).toBeVisible();
  await dialog.getByRole("button", { name: "完成", exact: true }).click();

  const afterPermanent = await (await request.get("/api/deep/scan")).json();
  const remainingPaths = afterPermanent.categories.flatMap(
    (c: { items: { name: string }[] }) => c.items.map((i) => i.name),
  );
  expect(remainingPaths).not.toContain("sample-project/node_modules");

  // 3. Switch theme via command palette
  if (testInfo.project.name === "desktop") {
    await page.keyboard.press("Meta+k");
    await expect(
      page.getByRole("dialog", { name: "快捷命令面板" }),
    ).toBeVisible();
    await page.getByRole("button", { name: /切换为浅色主题/ }).click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
    await page.getByRole("button", { name: "系统概览", exact: true }).click();
    await noOverflow();
    await screenshot("dashboard-light");
  }

  expect(errors).toEqual([]);
});
