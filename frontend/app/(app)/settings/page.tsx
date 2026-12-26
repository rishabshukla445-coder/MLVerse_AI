import type { Metadata } from "next";
import Link from "next/link";
import { Badge, Card, PageHeader } from "@/components/ui/primitives";

export const metadata: Metadata = { title: "Settings" };

export default function SettingsPage() {
  return (
    <>
      <PageHeader title="Settings" description="Your preferences." />
      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <h2 className="text-sm font-semibold uppercase tracking-wide text-muted">Appearance</h2>
          <p className="mt-3 flex items-center justify-between text-sm">
            <span>Theme</span>
            <Badge tone="accent">Dark</Badge>
          </p>
          <p className="mt-3 text-sm text-muted">A light theme is not available yet.</p>
        </Card>
        <Card>
          <h2 className="text-sm font-semibold uppercase tracking-wide text-muted">Account</h2>
          <p className="mt-3 text-sm text-muted">
            Sign in to keep your progress and quiz scores across devices.
          </p>
          <p className="mt-3 text-sm">
            <Link href="/account" className="text-accent underline underline-offset-2">
              Manage your account
            </Link>
          </p>
        </Card>
      </div>
    </>
  );
}
