import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const m = vi.hoisted(() => ({ login: vi.fn(), register: vi.fn(), cfg: vi.fn() }));

vi.mock("@/lib/api/client", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api/client")>("@/lib/api/client");
  return { ...actual, api: { login: m.login, register: m.register }, getPublicConfig: m.cfg };
});
vi.mock("@/components/ui/CaptchaWidget", () => ({
  CaptchaWidget: ({ onToken }: { onToken: (t: string) => void }) => (
    <button type="button" onClick={() => onToken("tok")}>solve</button>
  ),
}));

import { ApiError } from "@/lib/api/client";
import { AccountView } from "./AccountView";

const cfg = { captcha_enabled: true, captcha_provider: "turnstile", captcha_site_key: "site" };

async function fill() {
  await userEvent.type(screen.getByLabelText("Email"), "a@b.co");
  await userEvent.type(screen.getByLabelText(/^Password/), "password1");
}

beforeEach(() => {
  vi.clearAllMocks();
  m.cfg.mockResolvedValue(cfg);
});

describe("AccountView CAPTCHA", () => {
  it("shows the widget in register mode and disables submit until a token exists", async () => {
    render(<AccountView />);
    await userEvent.click(screen.getByRole("tab", { name: "Create account" }));
    await screen.findByText("solve");
    const submit = screen.getByRole("button", { name: "Create account" }) as HTMLButtonElement;
    expect(submit).toBeDisabled();
    await userEvent.click(screen.getByText("solve"));
    expect(submit).toBeEnabled();
  });

  it("does not show the widget in login mode until a 428", async () => {
    m.login.mockRejectedValueOnce(new ApiError("needs captcha", "captcha_required", 428));
    render(<AccountView />);
    await waitFor(() => expect(m.cfg).toHaveBeenCalled());
    expect(screen.queryByText("solve")).toBeNull();
    await fill();
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await screen.findByText("solve");
    await userEvent.click(screen.getByText("solve"));
    m.login.mockRejectedValueOnce(new ApiError("x", "captcha_invalid", 403));
    await userEvent.click(screen.getAllByRole("button", { name: "Sign in" }).find((b) => b.getAttribute("type") === "submit")!);
    expect(m.login).toHaveBeenLastCalledWith("a@b.co", "password1", "tok");
    expect(await screen.findByRole("alert")).toHaveTextContent("Verification failed or expired. Please try again.");
  });

  it("shows the retry-after message on 503", async () => {
    m.register.mockRejectedValueOnce(new ApiError("x", "captcha_unavailable", 503, undefined, 12));
    render(<AccountView />);
    await userEvent.click(screen.getByRole("tab", { name: "Create account" }));
    await fill();
    await userEvent.click(await screen.findByText("solve"));
    await userEvent.click(screen.getAllByRole("button", { name: "Create account" }).find((b) => b.getAttribute("type") === "submit")!);
    expect(await screen.findByRole("alert")).toHaveTextContent("Please try again in 12 seconds.");
  });

  it("shows no widget when CAPTCHA is disabled", async () => {
    m.cfg.mockResolvedValue({ ...cfg, captcha_enabled: false });
    render(<AccountView />);
    await userEvent.click(screen.getByRole("tab", { name: "Create account" }));
    await waitFor(() => expect(m.cfg).toHaveBeenCalled());
    expect(screen.queryByText("solve")).toBeNull();
  });
});
