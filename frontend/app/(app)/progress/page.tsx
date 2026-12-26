import type { Metadata } from "next";
import { ProgressView } from "@/components/progress/ProgressView";
import { PageHeader } from "@/components/ui/primitives";

export const metadata: Metadata = { title: "My Progress" };

export default function ProgressPage() {
  return (
    <>
      <PageHeader title="My Progress" description="Track the lessons you have completed." />
      <ProgressView />
    </>
  );
}