import type { Metadata } from "next";
import { ExplorerIndex } from "@/components/explorer/ExplorerIndex";
import { PageHeader } from "@/components/ui/primitives";

export const metadata: Metadata = { title: "Visualize" };

export default function VisualizePage() {
  return (
    <>
      <PageHeader title="Visualize" description="See how every algorithm behaves. Change the data and the settings and watch the result update." />
      <ExplorerIndex />
    </>
  );
}