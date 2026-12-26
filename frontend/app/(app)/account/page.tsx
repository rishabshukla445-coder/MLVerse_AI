import type { Metadata } from "next";
import { AccountView } from "@/components/account/AccountView";
import { PageHeader } from "@/components/ui/primitives";

export const metadata: Metadata = { title: "Account" };

export default function AccountPage() {
  return (
    <>
      <PageHeader title="Account" description="Sign in to save your progress. Everything else works without an account." />
      <AccountView />
    </>
  );
}