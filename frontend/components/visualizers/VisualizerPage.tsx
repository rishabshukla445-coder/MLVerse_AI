"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useSyncExternalStore } from "react";
import { LoadingState } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/primitives";
import { GradientDescentViz } from "./GradientDescentViz";
import { KMeansViz } from "./KMeansViz";
import { LinearRegressionViz } from "./LinearRegressionViz";
import { ThresholdViz } from "./ThresholdViz";
import { visualizers } from "./registry";

const noop = () => () => {};

export function VisualizerPage() {
  const { id } = useParams<{ id: string }>();
  // Render demos only in the browser: their maths (Math.log, Math.cos) can differ in the last
  // decimal between server and browser, which caused hydration mismatches in the SVG.
  const mounted = useSyncExternalStore(noop, () => true, () => false);
  const info = visualizers.find((v) => v.id === id);
  if (!info)
    return (
      <EmptyState
        title="Visualizer not found"
        description="This visualizer does not exist."
        action={<Link href="/visualize" className="text-sm text-accent underline">Back to Visualize</Link>}
      />
    );
  return (
    <>
      <nav aria-label="Breadcrumb" className="mb-3 text-sm text-muted">
        <Link href="/visualize" className="hover:text-fg">Visualize</Link> / <span className="text-fg">{info.title}</span>
      </nav>
      {!mounted && <LoadingState label="Loading demonstration" />}
      {mounted && id === "linear-regression" && <LinearRegressionViz />}
      {mounted && id === "classification-threshold" && <ThresholdViz />}
      {mounted && id === "kmeans" && <KMeansViz />}
      {mounted && id === "gradient-descent" && <GradientDescentViz />}
      <p className="mt-6 text-sm text-muted">
        Read the full lesson:{" "}
        <Link href={`/learn/${info.lessonSection}/${info.lessonSlug}`} className="text-accent underline underline-offset-2">
          {info.title}
        </Link>
      </p>
    </>
  );
}