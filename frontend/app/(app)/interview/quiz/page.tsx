import type { Metadata } from "next";
import Link from "next/link";
import { QuizHub } from "@/components/quiz/QuizHub";
import { PageHeader } from "@/components/ui/primitives";

export const metadata: Metadata = { title: "Practice Quiz" };

export default function QuizPage() {
  return (
    <>
      <PageHeader title="Practice Quiz" description="Multiple-choice questions with explanations, drawn at random from the lessons." />
      <nav aria-label="Interview sections" className="mb-4 flex gap-4 text-sm">
        <Link href="/interview" className="text-muted hover:text-fg">Interview questions</Link>
        <span className="border-b-2 border-accent pb-1 text-fg" aria-current="page">Practice quiz</span>
      </nav>
      <QuizHub />
    </>
  );
}