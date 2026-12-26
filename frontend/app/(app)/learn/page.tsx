import type { Metadata } from "next";
import { SectionGrid } from "@/components/lessons/SectionGrid";
import { PageHeader } from "@/components/ui/primitives";

export const metadata: Metadata = { title: "Learn" };

export default function LearnPage() {
  return (
    <>
      <PageHeader
        title="Learn"
        description="Six learning sections, from classical machine learning to agentic AI. Lesson content is being added module by module."
      />
      <SectionGrid />
    </>
  );
}
