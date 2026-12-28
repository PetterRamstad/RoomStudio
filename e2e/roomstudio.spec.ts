import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { API_PATTERN, mockApi } from "./fixtures/api";
import { roomPng } from "./fixtures/png";

// The photo tools, connection status and result review are only displayed in the Furniture editor workspace.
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
  await expect(page.locator(".mask-image-stage canvas")).toBeVisible();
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

const roomPanel = (page: Page) => page.getByRole("complementary", { name: "Room and furniture" });
const itemPanel = (page: Page) => page.getByRole("complementary", { name: "Selected furniture" });
const planItem = (page: Page, name: string) => page.locator("svg.plan-svg").getByRole("button", { name: new RegExp(`^${name},`) });

test.beforeEach(async ({ page }) => {
  await mockApi(page);
  await page.goto("/");
});

test("loads and shows connection status from the mocked API", async ({ page }) => {
  await expect(page.getByRole("heading", { name: "RoomStudio" })).toBeVisible();
  await openFurnitureEditor(page);
  await expect(page.getByText("Connected to the local server")).toBeVisible();
  await page.getByText("Connection", { exact: true }).click();
  await expect(page.locator(".wf-service-row", { hasText: "Local API" })).toContainText("ready");
  await expect(page.locator(".wf-service-row", { hasText: "SwarmUI" })).toContainText("reachable");
  await expect(page.getByText("Mocked dependency status for E2E tests.")).toBeVisible();
});

test("switching workspaces preserves room settings and the source photo", async ({ page }) => {
  await roomPanel(page).getByLabel("Width (m)").fill("6.5");
  await uploadRoomPhoto(page);
  await expect(page.getByRole("img", { name: "Current source room photo" })).toBeVisible();

  await page.getByRole("button", { name: "Planner" }).click();
  await expect(page.getByRole("button", { name: "Planner" })).toHaveAttribute("aria-pressed", "true");
  await expect(roomPanel(page).getByLabel("Width (m)")).toHaveValue("6.5");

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
  const empty = "Paint over the one piece you want to replace";

  await expect(undo).toBeDisabled();
  await expect(maskStatus).toHaveText(empty);

  await paintStroke(page, 0.2, 0.5);
  await expect(maskStatus).toHaveText("Marked area ready");
  await expect(undo).toBeEnabled();
  await expect(redo).toBeDisabled();

  await undo.click();
  await expect(maskStatus).toHaveText(empty);
  await expect(redo).toBeEnabled();

  await redo.click();
  await expect(maskStatus).toHaveText("Marked area ready");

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
  await page.getByLabel("Replace it with").fill("A green velvet sofa");
  await page.getByRole("button", { name: "Replace marked furniture" }).click();

  await expect(page.getByRole("heading", { name: "Review your furniture replacement" })).toBeVisible();
  const slider = page.getByRole("slider", { name: /compare original and generated/i });
  await expect(slider).toBeVisible();
  await slider.fill("25");
  await expect(slider).toHaveAttribute("aria-valuetext", "25% original, 75% generated");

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
  await page.getByLabel("Replace it with").fill("A green velvet sofa");
  await page.getByRole("button", { name: "Replace marked furniture" }).click();

  await expect(page.getByText("Mock generation failure.")).toBeVisible();
  await expect(page.locator(".mask-status")).toHaveText("Marked area ready");
  await expect(page.getByRole("button", { name: "Remove uploaded room photo" })).toBeVisible();
});

test("3D view mounts a WebGL canvas in the planner", async ({ page }) => {
  const canvas = page.locator(".three-room canvas");
  await expect(canvas).toBeVisible({ timeout: 15_000 });
  const hasGl = await canvas.evaluate((el) => {
    const c = el as HTMLCanvasElement;
    return !!(c.getContext("webgl2") || c.getContext("webgl"));
  });
  expect(hasGl).toBe(true);
});

test("floor plan view is usable", async ({ page }) => {
  await page.getByRole("button", { name: "Floor plan" }).click();
  await expect(page.locator("svg.plan-svg")).toBeVisible();
});

test("measurements apply on Enter, accept a comma and never pass through half-typed values", async ({ page }) => {
  const width = roomPanel(page).getByLabel("Width (m)");
  await width.fill("1");
  await width.pressSequentially("2,5");
  await expect(itemPanel(page).getByLabel("From left wall (m)")).toHaveValue("1.4");
  await width.press("Enter");
  await expect(width).toHaveValue("12.5");
  await width.fill("");
  await width.blur();
  await expect(width).toHaveValue("12.5");
});

test("the layout survives a reload", async ({ page }) => {
  await page.getByRole("button", { name: "Add bed" }).click();
  await itemPanel(page).getByLabel("Name").fill("Guest bed");
  await page.reload();
  await expect(itemPanel(page).getByRole("button", { name: /Guest bed/ })).toBeVisible();
});

test("a floor plan drag moves one piece and undoes as one step", async ({ page }) => {
  await page.getByRole("button", { name: "Floor plan" }).click();
  const plant = planItem(page, "Plant");
  const box = await plant.boundingBox();
  if (!box) throw new Error("plant has no box");
  const x = box.x + box.width / 2, y = box.y + box.height / 2;
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x, y + 100, { steps: 6 });
  await page.mouse.move(x, y + 200, { steps: 6 });
  await page.mouse.up();
  const fromBack = itemPanel(page).getByLabel("From back wall (m)");
  await expect(fromBack).not.toHaveValue("0.15");
  await page.keyboard.press("Control+z");
  await expect(fromBack).toHaveValue("0.15");
  await expect(page.getByRole("button", { name: "Undo" })).toBeDisabled();
});

test("the floor plan works from the keyboard", async ({ page }) => {
  await page.getByRole("button", { name: "Floor plan" }).click();
  await planItem(page, "Sofa").focus();
  await page.keyboard.press("ArrowRight");
  await expect(itemPanel(page).getByLabel("From left wall (m)")).toHaveValue("1.45");
  await page.keyboard.press("r");
  await expect(itemPanel(page).getByLabel("Width (m)")).toHaveValue("0.9");
  await expect(itemPanel(page).getByLabel("Depth (m)")).toHaveValue("2.2");
  await page.keyboard.press("Delete");
  await expect(planItem(page, "Sofa")).toHaveCount(0);
});

test("furniture can be dragged in the 3D view", async ({ page }) => {
  const canvas = page.locator(".three-room canvas");
  await expect(canvas).toBeVisible({ timeout: 15_000 });
  await page.waitForTimeout(500);
  const box = await canvas.boundingBox();
  if (!box) throw new Error("no canvas");
  // Finds the sofa by looking for the grab cursor along a line through the middle of the room.
  let grab: { x: number; y: number } | null = null;
  for (let step = 0.3; step < 0.7 && !grab; step += 0.02) {
    const point = { x: box.x + box.width * 0.5, y: box.y + box.height * step };
    await page.mouse.move(point.x, point.y);
    if (await canvas.evaluate((el) => (el as HTMLCanvasElement).style.cursor === "grab")) grab = point;
  }
  if (!grab) throw new Error("no furniture under the pointer");
  await page.mouse.down();
  await page.mouse.move(grab.x - 60, grab.y + 20, { steps: 6 });
  await page.mouse.up();
  await expect(page.getByRole("button", { name: "Undo" })).toBeEnabled();
});

test("overlapping furniture is flagged", async ({ page }) => {
  await itemPanel(page).getByLabel("From back wall (m)").fill("1.2");
  await itemPanel(page).getByLabel("From back wall (m)").press("Enter");
  await expect(itemPanel(page).getByText("Overlaps Coffee table.")).toBeVisible();
});

test("a layout file can be saved, opened and rejected", async ({ page }) => {
  await page.getByRole("button", { name: "Files" }).click();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Save layout file" }).click();
  expect((await download).suggestedFilename()).toBe("room-design.json");

  const input = page.getByLabel("Layout file", { exact: true });
  await input.setInputFiles({ name: "bad.json", mimeType: "application/json", buffer: Buffer.from("{\"a\":1}") });
  await expect(page.getByText("This is not a RoomStudio layout file.")).toBeVisible();

  // The format exported by version 0.3, before furniture kinds and rotation existed.
  const old = { version: 1, room: { width: 3, depth: 3, height: 2.6, type: "Bedroom", style: "Japandi" }, prompt: "Calm", items: [{ id: "bed", name: "Bed", x: 9, z: 0, w: 2, d: 1.7, color: "#667b91" }] };
  await input.setInputFiles({ name: "old.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(old)) });
  await expect(page.getByText("Opened old.json.")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(roomPanel(page).getByLabel("Room type")).toHaveValue("Bedroom");
  await itemPanel(page).getByRole("button", { name: /Bed/ }).click();
  await expect(itemPanel(page).getByLabel("From left wall (m)")).toHaveValue("1");
});

test("the room exports as a GLB file", async ({ page }) => {
  await page.getByRole("button", { name: "Files" }).click();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export room as GLB" }).click();
  const path = await (await download).path();
  await page.getByLabel("GLB file", { exact: true }).setInputFiles({ name: "room.glb", mimeType: "model/gltf-binary", buffer: readFileSync(path) });
  await expect(page.getByText(/Imported room.glb/)).toBeVisible();
});

test("the replacement request names the furniture in the photo, not the planner selection", async ({ page }) => {
  await uploadRoomPhoto(page);
  const submit = page.getByRole("button", { name: "Replace marked furniture" });
  await expect(submit).toBeDisabled();
  await paintStroke(page, 0.2, 0.5);
  await page.getByLabel("What are you replacing?").fill("Bookshelf");
  await page.getByLabel("Replace it with").fill("A low oak bench");
  const request = page.waitForRequest(/\/api\/design\/generate/);
  await submit.click();
  const body = (await request).postDataJSON();
  expect(body.targetFurniture).toBe("Bookshelf");
  expect(body.prompt).toBe("A low oak bench");
  expect(body.maskImage).toMatch(/^data:image\/png/);
});

test("the painted area is kept after looking at the result", async ({ page }) => {
  await uploadRoomPhoto(page);
  await paintStroke(page, 0.2, 0.5);
  await page.getByLabel("Replace it with").fill("A green velvet sofa");
  await page.getByRole("button", { name: "Replace marked furniture" }).click();
  await page.getByRole("button", { name: "Change marked area" }).click();
  await expect(page.getByRole("button", { name: "Undo last mask stroke" })).toBeEnabled();
  await expect(page.locator(".mask-status")).toHaveText("Marked area ready");
});

test("nothing scrolls sideways on a phone", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  const overflow = () => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(await overflow()).toBeLessThanOrEqual(0);
  await uploadRoomPhoto(page);
  for (const summary of await page.locator(".tool > summary").all()) await summary.click();
  expect(await overflow()).toBeLessThanOrEqual(0);
});
