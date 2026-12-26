import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const scripts = () => Array.from(document.head.querySelectorAll("script")).filter((s) => s.src.includes("turnstile"));

function stubTurnstile() {
  const handlers: { callback?: (t: string) => void; expired?: () => void } = {};
  const api = {
    render: vi.fn((_el: HTMLElement, o: Record<string, unknown>) => {
      handlers.callback = o.callback as (t: string) => void;
      handlers.expired = o["expired-callback"] as () => void;
      return "w1";
    }),
    reset: vi.fn(),
    remove: vi.fn(),
  };
  (window as unknown as { turnstile: typeof api }).turnstile = api;
  return { api, handlers };
}

async function load() {
  vi.resetModules();
  return (await import("./CaptchaWidget")).CaptchaWidget;
}

beforeEach(() => {
  document.head.innerHTML = "";
  delete (window as unknown as { turnstile?: unknown }).turnstile;
});

describe("CaptchaWidget", () => {
  it("loads the provider script lazily, once, and renders with the site key", async () => {
    const CaptchaWidget = await load();
    expect(scripts()).toHaveLength(0);
    const { api, handlers } = stubTurnstile();
    delete (window as unknown as { turnstile?: unknown }).turnstile;
    const onToken = vi.fn();
    const onExpire = vi.fn();
    const props = { siteKey: "site", provider: "turnstile", onToken, onExpire };
    render(<><CaptchaWidget {...props} /><CaptchaWidget {...props} /></>);
    expect(scripts()).toHaveLength(1);
    (window as unknown as { turnstile: typeof api }).turnstile = api;
    scripts()[0].onload?.(new Event("load"));
    await waitFor(() => expect(api.render).toHaveBeenCalledTimes(2));
    expect(api.render.mock.calls[0][1]).toMatchObject({ sitekey: "site" });
    handlers.callback?.("tok");
    handlers.expired?.();
    expect(onToken).toHaveBeenCalledWith("tok");
    expect(onExpire).toHaveBeenCalled();
  });

  it("resets the widget when resetKey changes", async () => {
    const CaptchaWidget = await load();
    const { api } = stubTurnstile();
    const props = { siteKey: "s", provider: "turnstile", onToken: vi.fn() };
    const { rerender } = render(<CaptchaWidget {...props} resetKey={0} />);
    await waitFor(() => expect(api.render).toHaveBeenCalled());
    rerender(<CaptchaWidget {...props} resetKey={1} />);
    expect(api.reset).toHaveBeenCalledWith("w1");
  });

  it("reports a load failure and retries by remounting", async () => {
    const CaptchaWidget = await load();
    const onError = vi.fn();
    render(<CaptchaWidget siteKey="s" provider="turnstile" onToken={vi.fn()} onError={onError} />);
    scripts()[0].onerror?.(new Event("error"));
    const retry = await screen.findByRole("button", { name: "Retry" });
    expect(onError).toHaveBeenCalled();
    await userEvent.click(retry);
    await waitFor(() => expect(scripts()).toHaveLength(1));
    expect(screen.queryByRole("button", { name: "Retry" })).toBeNull();
  });
});
