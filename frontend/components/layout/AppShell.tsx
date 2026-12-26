"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { primaryNav, secondaryNav, type NavItem } from "@/lib/nav";
import { syncWithServer } from "@/lib/progress";
import { setSidebarCollapsed, useSidebarCollapsed } from "@/lib/sidebar";
import { AuthBadge } from "@/components/account/AuthBadge";

function NavIcon({ d }: { d: string }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      className="h-5 w-5 shrink-0"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={d} />
    </svg>
  );
}

function NavList({
  items,
  pathname,
  onNavigate,
  label,
}: {
  items: NavItem[];
  pathname: string;
  onNavigate?: () => void;
  label: string;
}) {
  return (
    <nav aria-label={label}>
      <ul className="space-y-1">
        {items.map((item) => {
          const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
          return (
            <li key={item.href}>
              <Link
                href={item.href}
                onClick={onNavigate}
                aria-current={active ? "page" : undefined}
                className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors ${
                  active
                    ? "bg-accent-strong/20 text-fg"
                    : "text-muted hover:bg-surface-2 hover:text-fg"
                }`}
              >
                <NavIcon d={item.icon} />
                <span>{item.label}</span>
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

function Brand() {
  return (
    <Link href="/dashboard" className="flex items-center gap-2 px-3 py-1">
      <span
        aria-hidden="true"
        className="grid h-8 w-8 place-items-center rounded-lg bg-gradient-to-br from-accent-strong to-violet text-sm font-bold text-white"
      >
        ML
      </span>
      <span className="font-brand text-base font-semibold tracking-tight">MLVerse AI</span>
    </Link>
  );
}

function SidebarContent({
  pathname,
  onNavigate,
  onCollapse,
}: {
  pathname: string;
  onNavigate?: () => void;
  onCollapse?: () => void;
}) {
  return (
    <div className="flex h-full flex-col gap-6 overflow-y-auto p-4">
      <div className="flex items-center justify-between gap-2">
        <Brand />
        {onCollapse && (
          <button
            type="button"
            onClick={onCollapse}
            aria-label="Hide navigation menu"
            title="Hide menu for a larger reading area"
            className="rounded-lg border border-line p-1.5 text-muted hover:text-fg"
          >
            <svg aria-hidden="true" viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M11 17l-5-5 5-5M18 17l-5-5 5-5" />
            </svg>
          </button>
        )}
      </div>
      <p className="font-brand -mt-4 bg-gradient-to-r from-accent via-violet to-ok bg-clip-text px-3 text-[0.7rem] font-medium uppercase leading-snug tracking-[0.14em] text-transparent">
        Your Universe of Artificial Intelligence
      </p>
      <NavList items={primaryNav} pathname={pathname} onNavigate={onNavigate} label="Primary" />
      <div className="mt-auto border-t border-line pt-4">
        <NavList
          items={secondaryNav}
          pathname={pathname}
          onNavigate={onNavigate}
          label="Secondary"
        />
      </div>
    </div>
  );
}

function BackButton({ pathname }: { pathname: string }) {
  const router = useRouter();
  const parent = pathname.split("/").slice(0, -1).join("/") || "/dashboard";
  return (
    <button
      type="button"
      onClick={() => (window.history.length > 1 ? router.back() : router.push(parent))}
      className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface/70 px-3 py-1.5 text-sm text-muted backdrop-blur-sm hover:border-accent/60 hover:text-fg"
    >
      <svg aria-hidden="true" viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M15 18l-6-6 6-6" />
      </svg>
      Back
    </button>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [drawerPath, setDrawerPath] = useState<string | null>(null);
  const drawerOpen = drawerPath === pathname;
  const closeRef = useRef<HTMLButtonElement>(null);
  const collapsed = useSidebarCollapsed();
  // Only inside a section (e.g. /learn/machine-learning), never on the top-level pages
  const showBack = pathname.split("/").filter(Boolean).length > 1;

  useEffect(() => {
    document.documentElement.dataset.sidebar = collapsed ? "collapsed" : "open";
  }, [collapsed]);

  useEffect(() => {
    syncWithServer().catch(() => undefined);
  }, []);

  useEffect(() => {
    if (!drawerOpen) return;
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setDrawerPath(null);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [drawerOpen]);

  return (
    <div className={`min-h-screen lg:grid ${collapsed ? "lg:grid-cols-[1fr]" : "lg:grid-cols-[16rem_1fr]"}`}>
      <a
        href="#main"
        className="sr-only z-50 rounded bg-accent-strong px-3 py-2 text-white focus:not-sr-only focus:fixed focus:left-3 focus:top-3"
      >
        Skip to content
      </a>

      <aside className={`sticky top-0 h-screen border-r border-line bg-surface/80 backdrop-blur-md ${collapsed ? "hidden" : "hidden lg:block"}`}>
        <SidebarContent pathname={pathname} onCollapse={() => setSidebarCollapsed(true)} />
      </aside>

      <div className="flex min-w-0 flex-col">
        <header className={`sticky top-0 z-30 flex items-center gap-3 border-b border-line bg-bg/90 px-4 py-3 backdrop-blur ${collapsed ? "" : "lg:hidden"}`}>
          <button
            type="button"
            aria-label="Open navigation menu"
            aria-expanded={drawerOpen}
            onClick={() => setDrawerPath(pathname)}
            className="rounded-lg border border-line p-2 text-fg lg:hidden"
          >
            <svg aria-hidden="true" viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
              <path d="M4 6h16M4 12h16M4 18h16" />
            </svg>
          </button>
          {collapsed && (
            <button
              type="button"
              onClick={() => setSidebarCollapsed(false)}
              aria-label="Show navigation menu"
              className="hidden rounded-lg border border-line p-2 text-fg lg:inline-flex"
            >
              <svg aria-hidden="true" viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
                <path d="M4 6h16M4 12h16M4 18h16" />
              </svg>
            </button>
          )}
          <Brand />
        </header>

        <div className="flex items-center justify-between gap-3 px-4 pt-4 sm:px-6 lg:px-8">
          <div>{showBack && <BackButton pathname={pathname} />}</div>
          <AuthBadge />
        </div>

        <main id="main" className={`mx-auto w-full flex-1 ${collapsed ? "max-w-[96rem]" : "max-w-6xl"} px-4 py-6 sm:px-6 lg:px-8 lg:py-6`}>
          {children}
        </main>

        <footer className="px-4 pb-6 pt-2 text-center text-xs text-muted sm:px-6 lg:px-8">
          Powered by{" "}
          <a
            href="https://the-anon-tech.vercel.app/"
            target="_blank"
            rel="noopener noreferrer"
            className="font-semibold text-fg underline-offset-2 hover:text-accent hover:underline"
          >
            THE ANON TECH
          </a>
        </footer>
      </div>

      {drawerOpen && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation menu">
          <button
            type="button"
            aria-label="Close navigation menu"
            className="absolute inset-0 bg-black/60"
            onClick={() => setDrawerPath(null)}
          />
          <div className="relative h-full w-72 max-w-[85vw] border-r border-line bg-surface">
            <button
              ref={closeRef}
              type="button"
              aria-label="Close navigation"
              onClick={() => setDrawerPath(null)}
              className="absolute right-3 top-3 rounded-lg border border-line p-1.5 text-muted hover:text-fg"
            >
              <svg aria-hidden="true" viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
                <path d="M6 6l12 12M18 6L6 18" />
              </svg>
            </button>
            <SidebarContent pathname={pathname} onNavigate={() => setDrawerPath(null)} />
          </div>
        </div>
      )}
    </div>
  );
}
