import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useCoachFormChecks } from "../../hooks/useFormChecks";
import { Badge, EmptyState, ErrorState, LoadingState, PageHeader, SectionTitle } from "../../components/ui";
import { Icon } from "../../components/Icon";
import { AnalysisResult } from "../../components/AnalysisResult";
import type { VideoAnalysis } from "../../lib/types";

function label(x: VideoAnalysis): string {
  return x.athlete?.display_name?.trim() || "Athlete";
}

/** Coach view: form checks submitted by athletes on the roster (read-only). */
export function FormReviews() {
  const { data, isLoading, error } = useCoachFormChecks();
  const [params] = useSearchParams();
  const [picked, setPicked] = useState<string | null>(params.get("id"));
  const rows = data ?? [];
  const current = rows.find((x) => x.id === picked) ?? rows.find((x) => x.status === "done");

  return (
    <div className="space-y-8">
      <PageHeader
        eyebrow="AI · Form checks"
        title="Form checks"
        subtitle="Video analyses your athletes submitted. Treat the numbers as estimates: you make the call."
      />
      {isLoading ? <LoadingState /> : null}
      {error ? <ErrorState message="Could not load form checks." /> : null}
      {!isLoading && !error && rows.length === 0 ? (
        <EmptyState
          title="No form checks yet"
          description="When an athlete on your roster analyses a set, it shows up here and you get a notification."
          icon={<Icon name="video" size={22} />}
        />
      ) : null}
      {rows.length > 0 ? (
        <div className="grid gap-8 lg:grid-cols-[320px_1fr]">
          <section>
            <SectionTitle>Latest</SectionTitle>
            <ul className="mt-3 space-y-2">
              {rows.map((x) => (
                <li key={x.id}>
                  <button
                    type="button"
                    onClick={() => setPicked(x.id)}
                    className={`ada-glass flex w-full items-center justify-between gap-3 rounded-2xl px-4 py-3 text-left text-sm transition hover:bg-white/[0.06] ${current?.id === x.id ? "ring-1 ring-ada-teal/50" : ""}`}
                  >
                    <span className="min-w-0">
                      <span className="block truncate font-medium text-ada-text">{label(x)}</span>
                      <span className="block truncate text-xs text-ada-muted">
                        Romanian deadlift{x.load_kg != null ? ` · ${x.load_kg} kg` : ""} · {new Date(x.created_at).toLocaleDateString()}
                      </span>
                    </span>
                    <span className="shrink-0 whitespace-nowrap">
                      <Badge tone={x.status === "done" ? "success" : "amber"}>
                        {x.status === "done" ? `${x.report?.reps.length ?? 0} reps` : "failed"}
                      </Badge>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
          <section className="min-w-0">
            {current?.status === "done" ? (
              <>
                <p className="mb-4 text-sm text-ada-text-2">
                  {label(current)} · {new Date(current.created_at).toLocaleString()}
                </p>
                <AnalysisResult a={current} />
              </>
            ) : current ? (
              <ErrorState message={current.error ?? "This analysis failed."} />
            ) : null}
          </section>
        </div>
      ) : null}
    </div>
  );
}
