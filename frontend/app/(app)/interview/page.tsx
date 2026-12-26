import type { Metadata } from "next";
import Link from "next/link";
import { InterviewView } from "@/components/interview/InterviewView";
import { PageHeader } from "@/components/ui/primitives";

export const metadata: Metadata = { title: "Interview Prep" };

export default function InterviewPage() {
  return (
    <>
      <PageHeader title="Interview Prep" description="Questions drawn from every published lesson. Filter by topic and difficulty." />
      <nav aria-label="Interview sections" className="mb-4 flex gap-4 text-sm">
        <span className="border-b-2 border-accent pb-1 text-fg" aria-current="page">Interview questions</span>
        <Link href="/interview/quiz" className="text-muted hover:text-fg">Practice quiz</Link>
      </nav>
      <InterviewView />
    </>
  );
}