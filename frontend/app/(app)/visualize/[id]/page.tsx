import type { Metadata } from "next";
import { VisualizerPage } from "@/components/visualizers/VisualizerPage";

export const metadata: Metadata = { title: "Visualizer" };

export default function Page() {
  return <VisualizerPage />;
}