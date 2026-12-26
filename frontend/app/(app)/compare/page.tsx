import type { Metadata } from "next";
import { CompareView } from "@/components/compare/CompareView";
import { PageHeader } from "@/components/ui/primitives";

export const metadata: Metadata = { title: "Compare Models" };

export default function ComparePage() {
  return (
    <>
      <PageHeader title="Compare Models" description="Compare experiments trained on the same dataset. All values come from real model runs." />
      <CompareView />
    </>
  );
}