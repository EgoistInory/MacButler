import { test, expect } from "@playwright/test";
import { mkdir } from "node:fs/promises";

const evidence =
  process.env.MACBUTLER_QA_DIR || "/private/tmp/macbutler-acceptance";

test("five maintenance views complete only sandbox operations", async ({
  page,
  request,
}, testInfo) => {
  const session = await (await request.get("/api/session")).json();
  expect(session.sandbox).toBe(true);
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
  const cleanup = async () => {
    const dialog = page.getByRole("dialog");
    await expect(
      dialog.getByRole("heading", { name: "清理预览", exact: true }),
    ).toBeVisible();
    await expect(
      dialog.getByRole("button", { name: "移入废纸篓", exact: true }),
    ).toBeDisabled();
    await dialog
      .getByRole("checkbox", {
        name: "我已核对路径，确认移入废纸篓",
        exact: true,
      })
      .check();
    await dialog
      .getByRole("button", { name: "移入废纸篓", exact: true })
      .click();
    await expect(
      dialog.getByRole("heading", { name: "处理结果", exact: true }),
    ).toBeVisible();
    await expect(dialog.getByText(/跳过\s*0\s*项/)).toBeVisible();
    await dialog.getByRole("button", { name: "完成", exact: true }).click();
    await expect(dialog).toHaveCount(0);
  };
  const confirmBrew = async (action: string) => {
    const dialog = page.getByRole("dialog");
    await expect(
      dialog.getByRole("button", { name: `确认${action}`, exact: true }),
    ).toBeDisabled();
    await dialog
      .getByRole("checkbox", {
        name: `我已核对软件，确认交由 Homebrew ${action}`,
        exact: true,
      })
      .check();
    await dialog
      .getByRole("button", { name: `确认${action}`, exact: true })
      .click();
    await expect(
      dialog.getByText("操作完成，软件列表已刷新。", { exact: true }),
    ).toBeVisible();
    await dialog.getByRole("button", { name: "完成", exact: true }).click();
  };

  await page.goto("/");
  await expect(page).toHaveTitle("MacButler");
  await expect(
    page.getByRole("heading", { name: "系统概览", exact: true }),
  ).toBeVisible();
  await expect(page.getByText("沙盒演示 · 不操作本机文件")).toBeVisible();
  await expect(page.getByText("磁盘总容量", { exact: true })).toBeVisible();
  await noOverflow();

  await page.getByRole("button", { name: "垃圾清理", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "预览清理", exact: true }),
  ).toBeDisabled();
  await page
    .getByRole("checkbox", { name: "选择应用缓存", exact: true })
    .check();
  await noOverflow();
  await screenshot("junk");
  await page.getByRole("button", { name: "预览清理", exact: true }).click();
  await screenshot("preview");
  await cleanup();
  const afterJunk = await (await request.get("/api/junk/scan")).json();
  expect(afterJunk.total_junk_bytes).toBe((368 + 720 + 192) * 1024 ** 2);
  await expect(
    page.getByRole("checkbox", { name: "选择应用缓存", exact: true }),
  ).toBeDisabled();

  await page.getByRole("button", { name: "应用卸载", exact: true }).click();
  await page
    .getByRole("textbox", { name: "搜索已安装应用", exact: true })
    .fill("no-such-app");
  await expect(page.getByText("没有匹配的应用", { exact: true })).toBeVisible();
  await page
    .getByRole("textbox", { name: "搜索已安装应用", exact: true })
    .fill("");
  await page.getByRole("button", { name: /^Finder 1\.2\.0/ }).click();
  await expect(
    page.getByRole("button", { name: "预览卸载", exact: true }),
  ).toBeDisabled();
  await page.getByRole("button", { name: "返回", exact: true }).click();
  await page.getByRole("button", { name: /^Studio 1\.2\.0/ }).click();
  await expect(
    page.getByRole("checkbox", {
      name: /选择关联 .*Group Containers\/TEAM\.com\.example\.studio/,
    }),
  ).not.toBeChecked();
  await noOverflow();
  await screenshot("app-drawer");
  await page.getByRole("button", { name: "预览卸载", exact: true }).click();
  await cleanup();
  const afterApps = await (await request.get("/api/apps")).json();
  expect(afterApps.apps.map((app: { name: string }) => app.name)).toEqual([
    "Finder",
    "Reader",
  ]);

  await page.getByRole("button", { name: "残留猎手", exact: true }).click();
  await page
    .getByRole("checkbox", { name: "选择残留 com.gone.editor", exact: true })
    .check();
  await noOverflow();
  await page.getByRole("button", { name: "预览清理", exact: true }).click();
  await cleanup();
  const afterOrphans = await (await request.get("/api/orphans")).json();
  expect(
    afterOrphans.orphans.some(
      (item: { identifier: string }) => item.identifier === "com.gone.editor",
    ),
  ).toBe(false);
  expect(
    afterOrphans.orphans.some(
      (item: { identifier: string }) =>
        item.identifier === "team.com.example.studio",
    ),
  ).toBe(true);

  await page.getByRole("button", { name: "软件管家", exact: true }).click();
  await page.getByRole("button", { name: "升级", exact: true }).click();
  await confirmBrew("升级");
  await expect(
    page.getByRole("button", { name: "升级", exact: true }),
  ).toHaveCount(0);
  await page.getByRole("tab", { name: "搜索软件", exact: true }).click();
  await page
    .getByRole("textbox", { name: "搜索 Cask 软件", exact: true })
    .fill("firefox");
  await page.getByRole("button", { name: "搜索", exact: true }).click();
  await page
    .locator(".software-row")
    .filter({ hasText: "firefox" })
    .getByRole("button", { name: "安装", exact: true })
    .click();
  await confirmBrew("安装");
  await page.getByRole("tab", { name: /^已安装/ }).click();
  await expect(
    page.getByRole("button", { name: "卸载 firefox", exact: true }),
  ).toBeVisible();
  await noOverflow();
  await screenshot("software");
  await page.getByRole("button", { name: "卸载 firefox", exact: true }).click();
  await expect(page.getByText(/无法保证从废纸篓恢复/)).toBeVisible();
  await confirmBrew("卸载");
  const afterBrew = await (await request.get("/api/brew/installed")).json();
  expect(afterBrew.casks.map((item: { token: string }) => item.token)).toEqual([
    "reader",
  ]);
  expect(afterBrew.casks[0].installed_version).toBe("2.0");
  await noOverflow();
  expect(errors).toEqual([]);
});
