import { test, expect } from "@playwright/test";
import { mkdir } from "node:fs/promises";

const evidence =
  process.env.MACBUTLER_QA_DIR || "/private/tmp/macbutler-acceptance";

test("smart care, space lens, maintenance, cli formulae and command palette work cleanly", async ({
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

  // 1. Dashboard Smart Care panel
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "系统概览", exact: true }),
  ).toBeVisible();
  await expect(page.getByText("智能体检 Smart Care")).toBeVisible();
  const smartCareBtn = page.getByRole("button", {
    name: "一键预览安全清理",
    exact: true,
  });
  await expect(smartCareBtn).toBeVisible();
  await noOverflow();
  if (await smartCareBtn.isEnabled()) {
    await smartCareBtn.click();
    const dialog = page.getByRole("dialog");
    await expect(
      dialog.getByRole("heading", { name: "清理预览", exact: true }),
    ).toBeVisible();
    await dialog.getByRole("button", { name: "取消", exact: true }).click();
    await expect(dialog).toHaveCount(0);
  }

  // 2. Space Lens: Directory Tree, Large Files, Duplicate Files
  await page.getByRole("button", { name: "空间透镜", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "空间透镜", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "主目录 ~", exact: true }),
  ).toBeVisible();
  await expect(page.locator(".lens-row").first()).toBeVisible();
  await noOverflow();
  await screenshot("space-lens");

  // Drill down into first directory and navigate back
  const firstDir = page.locator("button.lens-row-trigger").first();
  if ((await firstDir.count()) > 0) {
    await firstDir.click();
    await expect(
      page.getByRole("button", { name: "上一级", exact: true }),
    ).toBeVisible();
    await noOverflow();
    await page.getByRole("button", { name: "上一级", exact: true }).click();
  }

  // Large files sub-tab
  await page.getByRole("tab", { name: /^大文件/ }).click();
  await expect(page.getByText(/大文件总计/)).toBeVisible();
  await noOverflow();

  // Duplicate files sub-tab
  await page.getByRole("tab", { name: /^重复文件/ }).click();
  await expect(page.getByText(/重复文件可释放冗余空间/)).toBeVisible();
  await noOverflow();

  // 3. System Maintenance: LaunchAgents & Toolbox
  await page.getByRole("button", { name: "系统维护", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "系统维护", exact: true }),
  ).toBeVisible();
  await expect(page.getByText("已检测启动代理", { exact: true })).toBeVisible();
  await noOverflow();
  await screenshot("maintenance-agents");

  // Trigger a sandbox LaunchAgent toggle if present (should safely show notice)
  const toggleBtn = page
    .locator(".agent-row")
    .getByRole("button", { name: /^(停用|启用)$/ })
    .first();
  if ((await toggleBtn.count()) > 0) {
    await toggleBtn.click();
    await expect(page.locator(".notice").first()).toBeVisible();
  }

  // Toolbox sub-tab
  await page.getByRole("tab", { name: /^系统维护工具箱/ }).click();
  await expect(page.locator(".task-card").first()).toBeVisible();
  const copyBtn = page
    .locator(".task-card")
    .getByRole("button", { name: "复制命令", exact: true })
    .first();
  await expect(copyBtn).toBeVisible();
  await copyBtn.click();
  await noOverflow();
  await screenshot("maintenance-toolbox");

  // 4. Software Manager: CLI Tools (Formulae + Brew Cleanup)
  await page.getByRole("button", { name: "软件管家", exact: true }).click();
  await page.getByRole("tab", { name: /^命令行工具/ }).click();
  await expect(
    page.getByText("Homebrew 下载缓存与旧版本归档", { exact: true }),
  ).toBeVisible();
  const previewBrewBtn = page.getByRole("button", {
    name: "预览 Brew 清理",
    exact: true,
  });
  await expect(previewBrewBtn).toBeVisible();
  await previewBrewBtn.click();
  await expect(page.getByText("清理预览 (dry-run)")).toBeVisible();
  await noOverflow();
  await screenshot("brew-formulae");

  // 5. Command Palette includes Space Lens & Maintenance shortcuts
  if (testInfo.project.name === "desktop") {
    await page.keyboard.press("Meta+k");
    const palette = page.getByRole("dialog", { name: "快捷命令面板" });
    await expect(palette).toBeVisible();
    await expect(
      palette.getByRole("button", { name: /前往 空间透镜/ }),
    ).toBeVisible();
    await expect(
      palette.getByRole("button", { name: /前往 系统维护/ }),
    ).toBeVisible();
    await palette.getByRole("button", { name: /前往 空间透镜/ }).click();
    await expect(
      page.getByRole("heading", { name: "空间透镜", exact: true }),
    ).toBeVisible();
  }

  expect(errors).toEqual([]);
});
