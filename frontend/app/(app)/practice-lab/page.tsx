import type { Metadata } from "next";
import { PracticeLab } from "@/components/practice-lab/PracticeLab";
import { PageHeader } from "@/components/ui/primitives";

export const metadata: Metadata = { title: "Practice Lab" };

export default function PracticeLabPage() {
  return (
    <>
      <PageHeader
        title="Practice Lab"
        description="Choose data, configure a model and train it. Every number shown here is computed by a real machine learning model trained on your data."
      />
      <PracticeLab />
    </>
  );
}