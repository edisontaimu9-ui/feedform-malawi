import type { ErrorDetail, ErrorEnvelope } from "../types/api";

export const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? "/api/v1";

/** The server refuses any change that does not carry this header (a cross-site forgery guard). */
export const CLIENT_HEADER = { "X-FeedForm-Client": "1" } as const;
const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

/** What the server can tell the app about the signed-in person's session. */
export type AuthEvent = "session_ended" | "password_change_required";
let authEventHandler: ((event: AuthEvent) => void) | null = null;

/** The auth provider registers here so that any failed call can end the session on screen. */
export function setAuthEventHandler(handler: ((event: AuthEvent) => void) | null): void {
  authEventHandler = handler;
}

// Paths where a 401 is an ordinary answer, not an ended session: a wrong password, or the first
// "who am I" before anybody has signed in.
const EXPECTED_401 = ["/auth/login", "/auth/me"];

function tellAuth(path: string, error: ApiError): void {
  if (!authEventHandler) return;
  if (error.status === 401 && !EXPECTED_401.some((p) => path.startsWith(p))) {
    authEventHandler("session_ended");
  } else if (error.status === 403 && error.code === "PASSWORD_CHANGE_REQUIRED") {
    authEventHandler("password_change_required");
  }
}

/** One place for every fetch: cookies, the client header on changes, and the network error. */
async function send(path: string, init: RequestInit, headers: Record<string, string>): Promise<Response> {
  const method = (init.method ?? "GET").toUpperCase();
  try {
    return await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      // The cookie is sent to our own origin by default; a separate API origin needs "include".
      credentials: API_BASE_URL.startsWith("http") ? "include" : "same-origin",
      headers: { ...headers, ...(SAFE_METHODS.has(method) ? {} : CLIENT_HEADER), ...(init.headers as Record<string, string>) },
    });
  } catch {
    throw new ApiError(0, "NETWORK_ERROR", "Cannot reach the server. Check your connection.");
  }
}

/** Every failed API call surfaces as an ApiError carrying the backend's error envelope fields. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: ErrorDetail[];
  readonly requestId: string | null;

  constructor(
    status: number,
    code: string,
    message: string,
    details: ErrorDetail[] = [],
    requestId: string | null = null,
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
    this.requestId = requestId;
  }
}

function isEnvelope(value: unknown): value is ErrorEnvelope {
  return (
    typeof value === "object" &&
    value !== null &&
    "error" in value &&
    typeof (value as ErrorEnvelope).error?.code === "string"
  );
}

async function failure(path: string, response: Response, body: unknown): Promise<never> {
  const error = isEnvelope(body)
    ? new ApiError(
        response.status,
        body.error.code,
        body.error.message,
        body.error.details,
        body.error.request_id,
      )
    : new ApiError(response.status, "HTTP_ERROR", `Request failed (${response.status})`);
  tellAuth(path, error);
  throw error;
}

async function jsonOrUndefined(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return undefined;
  }
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await send(path, init ?? {}, { "Content-Type": "application/json" });
  if (response.status === 204) return undefined as T;
  const body = await jsonOrUndefined(response);
  if (!response.ok) return failure(path, response, body);
  return body as T;
}

export async function requestText(path: string): Promise<string> {
  const response = await send(path, {}, {});
  if (!response.ok) return failure(path, response, await jsonOrUndefined(response));
  return response.text();
}

/** A file the server sent, ready to be saved. */
export interface Download {
  blob: Blob;
  filename: string;
}

/** The file name the server asked for, or `fallback` when it did not say. */
export function filenameFrom(header: string | null, fallback: string): string {
  const match = header?.match(/filename="?([^";]+)"?/i);
  return match ? match[1].trim() : fallback;
}

/** Fetches a file (PDF, CSV, Excel). A refusal arrives as the usual error envelope. */
export async function requestFile(path: string, fallbackName: string, init?: RequestInit): Promise<Download> {
  const response = await send(path, init ?? {}, init?.body === undefined ? {} : { "Content-Type": "application/json" });
  if (!response.ok) return failure(path, response, await jsonOrUndefined(response));
  return {
    blob: await response.blob(),
    filename: filenameFrom(response.headers.get("Content-Disposition"), fallbackName),
  };
}

/** Builds "?a=1&b=2", skipping empty values. */
export function qs(params: Record<string, string | number | boolean | null | undefined>): string {
  const entries = Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "");
  if (entries.length === 0) return "";
  return "?" + new URLSearchParams(entries.map(([k, v]) => [k, String(v)])).toString();
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, data?: unknown) =>
    request<T>(path, { method: "POST", body: data === undefined ? undefined : JSON.stringify(data) }),
  patch: <T>(path: string, data: unknown) =>
    request<T>(path, { method: "PATCH", body: JSON.stringify(data) }),
  delete: (path: string) => request<void>(path, { method: "DELETE" }),
  postCsv: <T>(path: string, csv: string) =>
    request<T>(path, { method: "POST", body: csv, headers: { "Content-Type": "text/csv" } }),
};
