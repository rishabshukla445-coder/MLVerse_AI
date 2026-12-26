import type { Metadata } from "next";
import { SectionDetail } from "@/components/lessons/SectionDetail";

export const metadata: Metadata = { title: "Learn" };

export default function SectionPage() {
  return <SectionDetail />;
}
