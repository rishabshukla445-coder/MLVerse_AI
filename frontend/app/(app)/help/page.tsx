import type { Metadata } from "next";
import Link from "next/link";
import { Card, PageHeader } from "@/components/ui/primitives";

export const metadata: Metadata = { title: "Help" };

const faqs = [
  {
    q: "Do I need an account?",
    a: "No. All lessons, visualizers, quizzes and the Practice Lab are open to everyone. Create a free account to keep your progress and quiz scores across devices.",
  },
  {
    q: "Where do I start?",
    a: "Open Learn and begin with the Machine Learning section. Each lesson has the theory, the math, a worked example, Python code, interview questions and a short quiz.",
  },
  {
    q: "Can I use my own data?",
    a: "Yes. In the Practice Lab, upload a CSV file with a header row (at least 10 rows), choose what to predict, and train a model. Your file is used only for your experiments and is removed automatically after a day.",
  },
  {
    q: "Are the results real?",
    a: "Yes. Practice Lab results and algorithm explorers come from real trained models. Step-by-step demos are labeled Illustrative demonstration.",
  },
  {
    q: "Can I download my trained model?",
    a: "Yes. After training, use Download .joblib on the results page. Open it only in a Python environment you trust.",
  },
  {
    q: "Are the AI-drafted lessons reliable?",
    a: "They are marked AI-drafted. They are a good starting point, but check important details, and use the quizzes and explorers to test your understanding.",
  },
  {
    q: "The page says it cannot connect.",
    a: "Check your internet connection and choose Try again. If the problem continues, wait a few minutes and reload the page.",
  },
];

export default function HelpPage() {
  return (
    <>
      <PageHeader title="Help" description="Answers to common questions." />
      <div className="space-y-4">
        {faqs.map((f) => (
          <Card key={f.q} as="article">
            <h2 className="font-semibold">{f.q}</h2>
            <p className="mt-1 text-sm text-muted">{f.a}</p>
          </Card>
        ))}
        <p className="text-sm text-muted">
          Back to{" "}
          <Link href="/dashboard" className="text-accent underline underline-offset-2">
            Dashboard
          </Link>
          .
        </p>
      </div>
    </>
  );
}
