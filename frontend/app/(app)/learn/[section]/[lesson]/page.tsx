import type { Metadata } from "next";
import { LessonView } from "@/components/lessons/LessonView";

export const metadata: Metadata = { title: "Lesson" };

export default function LessonPage() {
  return <LessonView />;
}