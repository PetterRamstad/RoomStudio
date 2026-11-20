import type { Page, Route } from "@playwright/test";
import { resultPng, toDataUrl } from "./png";

/** Synthetic JSON matching the shapes the frontend reads (see src/RoomStudioWorkflow.tsx). */
export const dependencyStatus = {
  localApi: { state: "ready" },
  swarmui: { state: "reachable", statusCode: 200 },
  vision: { state: "not_configured", message: "mock" },
  inspatio: { state: "not_configured", ready: false },
  checkedAt: "2026-01-01T00:00:00Z",
  note: "Mocked dependency status for E2E tests.",
};

export const products = [
  {
    id: "prod-1",
    name: "Mock oak armchair",
    category: "chair",
    source: "mock",
    productUrl: null,
    imageUrl: null,
    attribution: null,
    dimensions: { widthMm: 700, heightMm: 800, depthMm: 750 },
    dimensionsVerified: false,
    styleTags: ["scandinavian"],
    colorMaterial: ["oak"],
    price: null,
  },
];

const cors = {
  "access-control-allow-origin": "*",
  "access-control-allow-headers": "*",
  "access-control-allow-methods": "GET,POST,PUT,DELETE,OPTIONS",
};

export const API_PATTERN = /^http:\/\/127\.0\.0\.1:8000\//;
export type MockOptions = { failGenerate?: boolean };

/** Intercepts every request to the API base. Nothing leaves the machine. */
export async function mockApi(page: Page, options: MockOptions = {}): Promise<void> {
  const json = (route: Route, body: unknown, status = 200) =>
    route.fulfill({ status, contentType: "application/json", headers: cors, body: JSON.stringify(body) });

  // styles.css @imports Google Fonts; keep tests offline and fast by stubbing it.
  await page.route(/^https:\/\/fonts\.(googleapis|gstatic)\.com\//, (route) =>
    route.fulfill({ status: 200, contentType: "text/css", body: "" }),
  );
  await page.route(API_PATTERN, async (route) => {
    const request = route.request();
    const { pathname } = new URL(request.url());
    if (request.method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });

    if (pathname === "/api/dependencies/status") return json(route, dependencyStatus);
    if (pathname === "/api/catalog/products") return json(route, { products });
    if (pathname === "/api/catalog/recommendations") return json(route, { products, profile: { version: 1 } });
    if (pathname === "/api/design/generate") {
      if (options.failGenerate) return json(route, { detail: "Mock generation failure." }, 500);
      return json(route, { imageDataUrl: toDataUrl(resultPng), message: "Mock generation completed." });
    }
    return json(route, { detail: `Unmocked route ${pathname}` }, 404);
  });
}
