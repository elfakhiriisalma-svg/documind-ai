// @vitest-environment jsdom
import React from "react";
import { afterEach, beforeEach, describe, it, expect, vi } from "vitest";
import { cleanup, render, screen, fireEvent } from "@testing-library/react";
import Landing from "./Landing";
import Auth from "./Auth";
import { documentState, stateName } from "./api";
import { Automation, Services } from "./Workspace";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
beforeEach(() => {
  history.replaceState({}, "", "/");
  localStorage.clear();
});
describe("public product and access", () => {
  it("shows real capabilities without fabricated accuracy claims", () => {
    render(<Landing />);
    expect(
      screen.getByRole("heading", { name: /Turn documents/ }),
    ).toBeTruthy();
    expect(screen.queryByText("98%")).toBeNull();
    expect(screen.getByText(/Illustrative document/)).toBeTruthy();
    expect(
      screen
        .getAllByRole("link", { name: /Get started/ })[0]
        .getAttribute("href"),
    ).toBe("/signup");
  });
  it("requires an invitation for registration", () => {
    render(<Auth path="/signup" onLogin={() => {}} />);
    expect(screen.getByText("An invitation is required.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Create account" })).toBeNull();
  });
  it("provides usable sign-in fields and reset navigation", () => {
    render(<Auth path="/signin" onLogin={() => {}} />);
    expect(screen.getByLabelText("Email address")).toBeTruthy();
    expect(screen.getByLabelText("Password").getAttribute("type")).toBe(
      "password",
    );
    expect(
      screen
        .getByRole("link", { name: "Forgot password?" })
        .getAttribute("href"),
    ).toBe("/forgot-password");
  });
  it("supports theme switching without storing credentials", () => {
    render(<Landing />);
    fireEvent.click(screen.getByRole("button", { name: "Use dark theme" }));
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(localStorage.length).toBe(1);
  });
  it("service cards link to working application routes", () => {
    render(<Services />);
    const links = screen.getAllByRole("link", { name: /Open service/ });
    expect(links.length).toBe(6);
    expect(
      links.every((a) => a.getAttribute("href")?.startsWith("/app/")),
    ).toBe(true);
  });
});
describe("honest document states", () => {
  it("does not equate text extraction with human approval", () => {
    expect(documentState({ status: "processed" })).toBe("pending");
    expect(
      documentState({ status: "processed", review_status: "approved" }),
    ).toBe("completed");
  });
  it("shows uncertainty and failures distinctly", () => {
    expect(documentState({ classification_status: "needs_review" })).toBe(
      "needs_review",
    );
    expect(documentState({ status: "failed", review_status: "approved" })).toBe(
      "failed",
    );
    expect(stateName("ready_for_review")).toBe("ready for review");
  });
});

describe("local automation controls", () => {
  it("documents local setup and pauses new requests without claiming the importer is running", async () => {
    let enabled = true;
    const fetcher = vi.fn(async (input: string, init?: RequestInit) => {
      if (input === "/api/auth/csrf")
        return new Response(JSON.stringify({ csrf_token: "test-csrf" }));
      if (input === "/api/platform/workflow") {
        if (init?.method === "PATCH") enabled = false;
        return new Response(
          JSON.stringify({ enabled, ingress_configured: false }),
        );
      }
      return new Response(JSON.stringify({ items: [], total: 0, limit: 10 }));
    });
    vi.stubGlobal("fetch", fetcher);
    render(<Automation toast={() => {}} />);
    const pause = await screen.findByRole("button", {
      name: "Pause new requests",
    });
    expect(
      screen.getByRole("heading", { name: "Local folder automation" }),
    ).toBeTruthy();
    expect(
      screen.getByText(/does not indicate that an importer is running/),
    ).toBeTruthy();
    fireEvent.click(pause);
    expect(
      await screen.findByRole("button", { name: "Enable new requests" }),
    ).toBeTruthy();
    const patch = fetcher.mock.calls.find(
      ([, init]) => init?.method === "PATCH",
    );
    expect(JSON.parse(patch?.[1]?.body as string)).toEqual({ enabled: false });
  });
});
