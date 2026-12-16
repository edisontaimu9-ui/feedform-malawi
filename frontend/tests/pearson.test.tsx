import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../src/App";
import { mockApi } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

const share = (name: string, concentration: number, parts: number, pct: number) => ({
  ingredient_id: null,
  name,
  source: "entered",
  verification: null,
  concentration,
  parts,
  inclusion_pct: pct,
  quantity_kg: pct,
});

const answer = {
  nutrient_code: "cp",
  nutrient_name: "Crude protein",
  unit: "pct",
  basis: "as-fed",
  target: 18,
  batch_kg: 100,
  total_parts: 36,
  a: share("Bran", 9, 27, 75),
  b: share("Soya", 45, 9, 25),
  notice: "Balances one nutrient only.",
};

async function fill() {
  render(
    <MemoryRouter initialEntries={["/pearson-square"]}>
      <App />
    </MemoryRouter>,
  );
  for (const [letter, value] of [["A", "9"], ["B", "45"]]) {
    await userEvent.selectOptions(screen.getByLabelText(`Source of ${letter}`), "entered");
    await userEvent.type(screen.getByLabelText(new RegExp(`Value of ${letter}`)), value);
  }
  await userEvent.type(screen.getByLabelText(/^Target/), "18");
  await userEvent.click(screen.getByRole("button", { name: "Calculate" }));
}

describe("Pearson Square page", () => {
  it("sends exact strings, shows the blend, and clears it when an input changes", async () => {
    const calls = mockApi({
      "GET /ingredients": () => ({ items: [], total: 0, page: 1, page_size: 200 }),
      "GET /nutrients": () => [],
      "POST /calculations/pearson-square": () => answer,
    });
    await fill();
    expect(await screen.findByText("75 kg Bran")).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "Pearson square" })).toHaveTextContent("27parts");
    expect(screen.getByText("Balances one nutrient only.")).toBeInTheDocument();
    expect(calls.find((c) => c.method === "POST")?.body).toMatchObject({ a: { value: "9" }, target: "18", batch_kg: "100" });
    await userEvent.type(screen.getByLabelText(/^Target/), "0");
    expect(screen.queryByText("75 kg Bran")).not.toBeInTheDocument();
  });

  it("drops an answer that arrives after an input has changed", async () => {
    let release = () => {};
    const gate = new Promise<void>((resolve) => (release = resolve));
    mockApi({
      "GET /ingredients": () => ({ items: [], total: 0, page: 1, page_size: 200 }),
      "GET /nutrients": () => [],
    });
    const normal = globalThis.fetch;
    vi.stubGlobal("fetch", async (input: string, init?: RequestInit) => {
      if (init?.method !== "POST") return normal(input, init);
      await gate;
      return new Response(JSON.stringify(answer));
    });
    await fill();
    await userEvent.type(screen.getByLabelText(/^Target/), "0");
    release();
    expect(await screen.findByRole("button", { name: "Calculate" })).toBeEnabled();
    expect(screen.queryByText("75 kg Bran")).not.toBeInTheDocument();
  });

  it("shows why a target cannot be reached", async () => {
    mockApi({
      "GET /ingredients": () => ({ items: [], total: 0, page: 1, page_size: 200 }),
      "GET /nutrients": () => [],
      "POST /calculations/pearson-square": () =>
        new Response(
          JSON.stringify({
            error: { code: "DOMAIN_RULE_VIOLATION", message: "Target is out of range", details: [] },
          }),
          { status: 422 },
        ),
    });
    await fill();
    expect(await screen.findByRole("alert")).toHaveTextContent("Target is out of range");
  });
});
