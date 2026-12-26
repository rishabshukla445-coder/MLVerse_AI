import type { Metadata } from "next";
import { GuestNotice } from "@/components/account/AuthBadge";
import { ContinueCard } from "@/components/dashboard/ContinueCard";
import { SectionGrid } from "@/components/lessons/SectionGrid";
import { ButtonLink, PageHeader } from "@/components/ui/primitives";

export const metadata: Metadata = { title: "Dashboard" };

export default function DashboardPage() {
  return (
    <>
      <PageHeader
        title="Welcome to MLVerse AI"
        description="Learn a concept, see how it works, experiment with data, and train real models."
      />

      <GuestNotice />

      <div className="grid gap-4 lg:grid-cols-3">
        <ContinueCard />
      </div>

      <section aria-labelledby="quick-actions" className="mt-8">
        <h2 id="quick-actions" className="mb-3 text-lg font-semibold">
          Quick actions
        </h2>
        <div className="flex flex-wrap gap-3">
          <ButtonLink href="/learn">Start learning</ButtonLink>
          <ButtonLink href="/visualize" tone="secondary">
            Open visualizer
          </ButtonLink>
          <ButtonLink href="/practice-lab" tone="secondary">
            New experiment
          </ButtonLink>
          <ButtonLink href="/interview" tone="secondary">
            Practice interview
          </ButtonLink>
        </div>
      </section>

      <section aria-labelledby="coverage" className="mt-8">
        <h2 id="coverage" className="mb-3 text-lg font-semibold">
          Topic coverage
        </h2>
        <SectionGrid compact />
      </section>
    </>
  );
}
