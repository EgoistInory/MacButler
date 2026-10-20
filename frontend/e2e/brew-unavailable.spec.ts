import { test, expect } from "@playwright/test";

test("missing Homebrew and unavailable settings leave maintenance usable", async ({
  page,
  request,
}) => {
  expect((await (await request.get("/api/session")).json()).sandbox).toBe(true);
  await page.goto("/");
  await page.getByRole("button", { name: "前往设置", exact: true }).click();
  await expect(page.getByText(/未能自动打开设置，请在系统设置/)).toBeVisible();
  await page.getByRole("button", { name: "软件管家", exact: true }).click();
  await expect(
    page.getByText(/未检测到 Homebrew，可继续使用其他清理功能/),
  ).toBeVisible();
  await expect(
    page.getByText("没有已安装的 Cask 软件", { exact: true }),
  ).toBeVisible();
  await page.getByRole("tab", { name: "搜索软件", exact: true }).click();
  await page
    .getByRole("textbox", { name: "搜索 Cask 软件", exact: true })
    .fill("firefox");
  await expect(
    page.getByRole("button", { name: "搜索", exact: true }),
  ).toBeDisabled();
  await page.getByRole("button", { name: "垃圾清理", exact: true }).click();
  await expect(
    page.getByRole("checkbox", { name: "选择应用缓存", exact: true }),
  ).toBeEnabled();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
});
