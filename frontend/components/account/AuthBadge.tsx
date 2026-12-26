"use client";

import Link from "next/link";
import { useAuth } from "@/lib/auth";
import { Badge } from "@/components/ui/primitives";

export function AuthBadge() {
  const auth = useAuth();
  return auth ? (
    <Badge tone="ok">Signed in as {auth.user.display_name}</Badge>
  ) : (
    <Link href="/account"><Badge tone="accent">Guest mode · Sign in</Badge></Link>
  );
}

export function GuestNotice() {
  const auth = useAuth();
  if (auth) return null;
  return (
    <div className="mb-6 rounded-lg border border-line bg-surface-2 p-4 text-sm text-muted">
      You are exploring as a guest. Progress is saved in this browser.{" "}
      <Link href="/account" className="text-accent underline underline-offset-2">Create a free account</Link> to keep it across devices.
    </div>
  );
}