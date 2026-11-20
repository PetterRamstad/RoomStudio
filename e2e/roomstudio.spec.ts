import { expect, test, type Page } from "@playwright/test";
import { API_PATTERN, mockApi } from "./fixtures/api";
import { roomPng } from "./fixtures/png";

// The photo tools, API status panel and result review are only displayed in the Furniture editor workspace.
const openFurnitureEditor = async (page: Page) => {
  await page.getByRole("button", { name: "Furniture editor" }).click();
  await expect(page.getByRole("button", { name: "Furniture editor" })).toHaveAttribute("aria-pressed", "true");
};

const uploadRoomPhoto = async (page: Page) => {
  await openFurnitureEditor(page);
  await page.locator('input[type="file"][accept*="image/png"]').setInputFiles({
    name: "room.png",
    mimeType: "image/png",
    buffer: roomPng,
  });
  await expect(page.getByRole("button", { name: "Remove uploaded room photo" })).toBeVisible();
  await expect(page.locator(".mask-editor-section canvas").first()).toBeVisible();
};

/** Drag a short stroke across the mask canvas. */
const paintStroke = async (page: Page, fromX: number, toX: number) => {
  const canvas = page.locator(".mask-image-stage canvas");
  await canvas.scrollIntoViewIfNeeded();
  const box = await canvas.boundingBox();
  if (!box) throw new Error("mask canvas has no bounding box");
  const y = box.y + box.height / 2;
  await page.mouse.move(box.x + box.width * fromX, y);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * ((fromX + toX) / 2), y + 10, { steps: 4 });
  await page.mouse.move(box.x + box.width * toX, y, { steps: 4 });
  await page.mouse.up();
};

test.beforeEach(async ({ page }) => {
  await mockApi(page);
  await page.goto("/");
});

test("loads and shows connection status from the mocked API", async ({ page }) => {
  await expect(page.getByRole("heading", { name: "Make space for better ideas." })).toBeVisible();
  await openFurnitureEditor(page);
  await expect(page.getByText("Configured endpoint")).toBeVisible();
  await expect(page.locator(".wf-service-row", { hasText: "Local API" })).toContainText("ready");
  await expect(page.locator(".wf-service-row", { hasText: "SwarmUI endpoint" })).toContainText("reachable");
  await expect(page.getByText("Mocked dependency status for E2E tests.")).toBeVisible();
});

test("switching workspaces preserves room settings and the source photo", async ({ page }) => {
  await page.getByRole("complementary").getByLabel("Width (m)").fill("6.5");
  await uploadRoomPhoto(page);
  await expect(page.getByRole("heading", { name: "Mark the furniture to replace" })).toBeVisible();
  await expect(page.getByRole("img", { name: "Current source room photo" })).toBeVisible();

  await page.getByRole("button", { name: "Planner" }).click();
  await expect(page.getByRole("button", { name: "Planner" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("complementary").getByLabel("Width (m)")).toHaveValue("6.5");

  await openFurnitureEditor(page);
  await expect(page.getByRole("img", { name: "Current source room photo" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Remove uploaded room photo" })).toBeVisible();
});

test("mask editor: paint, undo, redo and clear", async ({ page }) => {
  await uploadRoomPhoto(page);
  const undo = page.getByRole("button", { name: "Undo last mask stroke" });
  const redo = page.getByRole("button", { name: "Redo mask stroke" });
  const clear = page.getByRole("button", { name: "Clear", exact: true });
  const maskStatus = page.locator(".mask-status");
  const empty = "Paint over the target furniture to create a mask";

  await expect(undo).toBeDisabled();
  await expect(maskStatus).toHaveText(empty);

  await paintStroke(page, 0.2, 0.5);
  await expect(maskStatus).toHaveText("Edit mask ready");
  await expect(undo).toBeEnabled();
  await expect(redo).toBeDisabled();

  await undo.click();
  await expect(maskStatus).toHaveText(empty);
  await expect(redo).toBeEnabled();

  await redo.click();
  await expect(maskStatus).toHaveText("Edit mask ready");

  // A new stroke after undo clears the redo history.
  await undo.click();
  await paintStroke(page, 0.3, 0.6);
  await expect(redo).toBeDisabled();

  await clear.click();
  await expect(maskStatus).toHaveText(empty);
  await expect(undo).toBeDisabled();
});

test("mocked result shows the before/after slider and a keyboard-closable preview", async ({ page }) => {
  await uploadRoomPhoto(page);
  await paintStroke(page, 0.2, 0.5);
  await page.getByRole("button", { name: /Replace marked furniture/ }).click();

  await expect(page.getByRole("heading", { name: "Review your furniture replacement" })).toBeVisible();
  const slider = page.getByRole("slider", { name: /compare original and generated/i });
  await expect(slider).toBeVisible();
  await slider.fill("25");
  await expect(page.getByText("25% original · 75% generated")).toBeVisible();

  const opener = page.getByRole("button", { name: "Open generated replacement at full size" });
  await opener.focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog", { name: "Generated replacement" });
  await expect(dialog).toBeVisible();
  await expect(page.getByRole("button", { name: "Close enlarged image preview" })).toBeFocused();

  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(opener).toBeFocused();
});

test("a failed generation keeps the photo and mask for retry", async ({ page }) => {
  await page.unroute(API_PATTERN);
  await mockApi(page, { failGenerate: true });
  await uploadRoomPhoto(page);
  await paintStroke(page, 0.2, 0.5);
  await page.getByRole("button", { name: /Replace marked furniture/ }).click();

  await expect(page.getByText("Mock generation failure.")).toBeVisible();
  await expect(page.locator(".mask-status")).toHaveText("Edit mask ready");
  await expect(page.getByRole("button", { name: "Remove uploaded room photo" })).toBeVisible();
});

test("3D view mounts a WebGL canvas in the planner", async ({ page }) => {
  const canvas = page.locator(".canvas-card canvas");
  await expect(canvas).toBeVisible({ timeout: 15_000 });
  const hasGl = await canvas.evaluate((el) => {
    const c = el as HTMLCanvasElement;
    return !!(c.getContext("webgl2") || c.getContext("webgl"));
  });
  expect(hasGl).toBe(true);
});

test("floor plan view is usable", async ({ page }) => {
  await page.getByRole("button", { name: "Floor plan" }).click();
  await expect(page.getByText("EDITABLE FLOOR PLAN")).toBeVisible();
  await expect(page.locator("svg.plan-svg")).toBeVisible();
});
