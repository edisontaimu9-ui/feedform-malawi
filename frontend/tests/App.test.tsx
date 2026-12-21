import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../src/App";
import { SignedInAs } from "./helpers";

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <SignedInAs><App /></SignedInAs>
    </MemoryRouter>,
  );
}

function stubApi(ready: boolean) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      if (url.endsWith("/meta/version")) {
        return new Response(
          JSON.stringify({ app: "FeedForm Malawi", version: "0.1.0", api_version: "v1", environment: "test" }),
        );
      }
      if (!ready) {
        return new Response(
          JSON.stringify({
            error: { code: "SERVICE_UNAVAILABLE", message: "Database is not reachable", details: [], request_id: "r1" },
          }),
          { status: 503 },
        );
      }
      return new Response(JSON.stringify({ status: "ready", database: "ok", schema_revision: "0002" }));
    }),
  );
}

afterEach(() => vi.unstubAllGlobals());

describe("App", () => {
  it("shows backend and database status on the dashboard", async () => {
    stubApi(true);
    renderAt("/");
    expect(await screen.findByText("Connected")).toBeInTheDocument();
    expect(screen.getByText("0002")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
  });

  it("shows the server's error message when the backend is not ready", async () => {
    stubApi(false);
    renderAt("/");
    expect(await screen.findByRole("alert")).toHaveTextContent("Database is not reachable");
    expect(screen.getByText(/Request ID: r1/)).toBeInTheDocument();
  });

  it("lists Reports as available and no longer shows any module as planned", async () => {
    stubApi(true);
    renderAt("/");
    expect(await screen.findByRole("link", { name: "Reports" })).toHaveAttribute("href", "/reports");
    expect(screen.queryByText(/planned, Phase/)).not.toBeInTheDocument();
    expect(screen.queryByText(/not built yet/)).not.toBeInTheDocument();
  });

  it("shows a not-found page for unknown routes", () => {
    stubApi(true);
    renderAt("/does-not-exist");
    expect(screen.getByRole("heading", { name: "Page not found" })).toBeInTheDocument();
  });

  it("always shows the safety notice", () => {
    stubApi(true);
    renderAt("/ingredients");
    expect(screen.getByText(/not automatically safe/)).toBeInTheDocument();
  });
});
