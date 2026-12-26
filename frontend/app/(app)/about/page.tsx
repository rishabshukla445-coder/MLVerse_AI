import type { Metadata } from "next";
import { Card, PageHeader } from "@/components/ui/primitives";

export const metadata: Metadata = { title: "About" };

export default function AboutPage() {
  return (
    <>
      <PageHeader
        title="About MLVerse AI"
        description="Learn, visualize, experiment and build."
      />
      <Card>
        <p className="text-sm">
          MLVerse AI is an interactive platform for learning machine learning and AI. Results shown
          in the Practice Lab come from real models trained on your data. Visualizations that are
          illustrative are labeled as such.
        </p>
        <p className="mt-3 text-sm text-muted">
          Covers Machine Learning, Deep Learning, NLP, Transformers, Generative AI and Agentic AI.
        </p>
      </Card>
    </>
  );
}
