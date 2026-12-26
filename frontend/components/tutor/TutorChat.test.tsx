import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const m = vi.hoisted(() => ({ chat: vi.fn(), ready: vi.fn(), cfg: vi.fn(), verify: vi.fn() }));

vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams() }));
vi.mock("@/lib/api/client", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api/client")>("@/lib/api/client");
  return { ...actual, api: { chat: m.chat, ready: m.ready }, getPublicConfig: m.cfg, verifyCaptcha: m.verify };
});
vi.mock("@/components/ui/CaptchaWidget", () => ({
  CaptchaWidget: ({ onToken }: { onToken: (t: string) => void }) => (
    <button type="button" onClick={() => onToken("tok")}>solve</button>
  ),
}));
vi.mock("@/components/ui/Markdown", () => ({ Markdown: ({ children }: { children: string }) => <p>{children}</p> }));

import { ApiError } from "@/lib/api/client";
import { clearVerified, getVerified } from "@/lib/captcha";
import { TutorChat } from "./TutorChat";

const reply = { data: { reply: "hello there", model: "m" } };

async function ask() {
  render(<TutorChat />);
  await userEvent.type(await screen.findByLabelText("Your question"), "What is overfitting?");
  await userEvent.click(screen.getByRole("button", { name: "Send" }));
}

beforeEach(() => {
  vi.clearAllMocks();
  clearVerified();
  m.ready.mockResolvedValue({ data: { ai_tutor_enabled: true } });
  m.cfg.mockResolvedValue({ captcha_enabled: true, captcha_provider: "turnstile", captcha_site_key: "site" });
  m.verify.mockResolvedValue({ data: { verified_token: "vt", expires_in: 600 } });
});

describe("TutorChat CAPTCHA", () => {
  it("shows the widget on captcha_required, verifies, retries once and stores nothing in web storage", async () => {
    m.chat.mockRejectedValueOnce(new ApiError("x", "captcha_required", 428)).mockResolvedValueOnce(reply);
    await ask();
    await userEvent.click(await screen.findByText("solve"));
    expect(await screen.findByText("hello there")).toBeInTheDocument();
    expect(m.verify).toHaveBeenCalledWith("tok");
    expect(m.chat).toHaveBeenCalledTimes(2);
    expect(getVerified()).toBe("vt");
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.length).toBe(0);
    expect(screen.queryByText("solve")).toBeNull();
  });

  it("clears the stored status and shows the widget again when challenged again", async () => {
    m.chat.mockRejectedValue(new ApiError("x", "captcha_required", 428));
    await ask();
    await userEvent.click(await screen.findByText("solve"));
    await waitFor(() => expect(m.chat).toHaveBeenCalledTimes(2));
    expect(await screen.findByText("solve")).toBeInTheDocument();
    expect(getVerified()).toBeNull();
    expect(m.chat).toHaveBeenCalledTimes(2);
  });

  it("shows the retry message on 503 from verify and keeps the message", async () => {
    m.chat.mockRejectedValueOnce(new ApiError("x", "captcha_required", 428));
    m.verify.mockRejectedValueOnce(new ApiError("x", "captcha_unavailable", 503, undefined, 7));
    await ask();
    await userEvent.click(await screen.findByText("solve"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Please try again in 7 seconds.");
    expect(screen.getByText("What is overfitting?")).toBeInTheDocument();
    expect(m.chat).toHaveBeenCalledTimes(1);
  });
});
