export class ApiRequestError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiRequestError";
    this.status = status;
  }
}

function responseDetail(payload: unknown, fallback: string): string {
  if (payload && typeof payload === "object" && "detail" in payload) {
    const detail = (payload as { detail?: unknown }).detail;
    if (typeof detail === "string" && detail.trim()) return detail;
  }
  return fallback;
}

function withAuthorization(headers: HeadersInit | undefined, token: string): Headers {
  const result = new Headers(headers);
  if (token.trim()) result.set("Authorization", "Bearer " + token.trim());
  return result;
}

async function readResponseBody(response: Response): Promise<unknown> {
  const type = response.headers.get("content-type") || "";
  if (type.includes("application/json")) {
    try {
      return await response.json();
    } catch {
      return null;
    }
  }
  try {
    return await response.text();
  } catch {
    return null;
  }
}

export async function requestJson<T>(
  url: string,
  init: RequestInit = {},
  token = "",
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, {
      ...init,
      headers: withAuthorization(init.headers, token),
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new Error("Could not reach the RoomStudio API. Check the backend URL and connection.");
  }

  const payload = await readResponseBody(response);
  if (!response.ok) {
    throw new ApiRequestError(
      responseDetail(payload, `Request failed (HTTP ${response.status}).`),
      response.status,
    );
  }
  if (payload === null || typeof payload !== "object") {
    throw new Error("The API returned an invalid JSON response.");
  }
  return payload as T;
}

export async function requestBlob(
  url: string,
  token = "",
  signal?: AbortSignal,
): Promise<Blob> {
  let response: Response;
  try {
    response = await fetch(url, {
      headers: withAuthorization(undefined, token),
      signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new Error("Could not download the requested RoomStudio asset. Check the backend connection.");
  }
  if (!response.ok) {
    const payload = await readResponseBody(response);
    throw new ApiRequestError(
      responseDetail(payload, `Asset request failed (HTTP ${response.status}).`),
      response.status,
    );
  }
  return response.blob();
}

export function waitFor(milliseconds: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal.aborted) {
      reject(new DOMException("Operation cancelled", "AbortError"));
      return;
    }
    const timeout = window.setTimeout(() => {
      signal.removeEventListener("abort", onAbort);
      resolve();
    }, milliseconds);
    const onAbort = () => {
      window.clearTimeout(timeout);
      signal.removeEventListener("abort", onAbort);
      reject(new DOMException("Operation cancelled", "AbortError"));
    };
    signal.addEventListener("abort", onAbort, { once: true });
  });
}
