import { useState } from "react";
import { Link, Navigate, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { supabase } from "../../lib/supabase";
import { useAthleteProfile } from "../../hooks/useProfile";
import { Badge, Button, Card, EmptyState, ErrorState, LoadingState, PageHeader, SectionTitle } from "../../components/ui";
import { ExerciseDetail } from "../../components/ExerciseDetail";
import { Icon } from "../../components/Icon";
import { HeroBanner } from "../../components/Media";
import { enumLabel, exerciseNames } from "../../i18n/labels";
import type { ProgramBlockWithExercise, ProgramDay, ExerciseLibrary } from "../../lib/types";
import { t } from "../../i18n";

interface DayWithBlocks {
  day: ProgramDay;
  blocks: ProgramBlockWithExercise[];
}

export function ProgramDetail() {
  const { programId } = useParams<{ programId: string }>();
  
  const { data: profile, isLoading: profileLoading } = useAthleteProfile();
  const [selectedBlock, setSelectedBlock] = useState<ProgramBlockWithExercise | null>(null);
  const [selectedExercise, setSelectedExercise] = useState<ExerciseLibrary | null>(null);

  const program = useQuery({
    queryKey: ["program-detail", programId],
    enabled: !!programId,
    queryFn: async () => {
      const { data, error } = await supabase
        .from("physique_programs")
        .select("*")
        .eq("id", programId!)
        .single();
      if (error) throw error;
      return data;
    },
  });

  const days = useQuery<DayWithBlocks[]>({
    queryKey: ["program-days-blocks", programId],
    enabled: !!programId,
    queryFn: async () => {
      // Fetch days
      const { data: dayRows, error: dayErr } = await supabase
        .from("physique_program_days")
        .select("*")
        .eq("program_id", programId!)
        .order("day_number", { ascending: true });
      if (dayErr) throw dayErr;

      if (!dayRows?.length) return [];

      // Fetch blocks for all days
      const dayIds = dayRows.map((d) => d.id);
      const { data: blockRows, error: blockErr } = await supabase
        .from("physique_program_blocks")
        .select("*")
        .in("day_id", dayIds)
        .order("order_index", { ascending: true });
      if (blockErr) throw blockErr;

      // Fetch exercise library entries for blocks with exercise_id
      const exerciseIds = (blockRows ?? [])
        .map((b) => b.exercise_id)
        .filter((id): id is string => id !== null);

      let exerciseMap: Record<string, ExerciseLibrary> = {};
      if (exerciseIds.length) {
        const { data: exerciseRows, error: exErr } = await supabase
          .from("physique_exercise_library")
          .select("*")
          .in("id", exerciseIds);
        if (!exErr && exerciseRows) {
          exerciseMap = Object.fromEntries(exerciseRows.map((e) => [e.id, e]));
        }
      }

      // Group blocks by day
      return dayRows.map((day) => ({
        day: day as ProgramDay,
        blocks: (blockRows ?? [])
          .filter((b) => b.day_id === day.id)
          .map((b) => ({
            ...b,
            exercise: b.exercise_id ? exerciseMap[b.exercise_id] ?? null : null,
          })) as ProgramBlockWithExercise[],
      }));
    },
  });

  if (profileLoading) return <LoadingState />;
  if (!profile) return <Navigate to="/onboard" replace />;

  if (program.isLoading || days.isLoading) return <LoadingState label={t("Loading training program…")} />;
  if (program.isError) return <ErrorState message={t("Could not load the training program. Please try again.")} />;
  if (!program.data) return <EmptyState title={t("Training program not found")} icon={<Icon name="layers" size={20} />} />;

  return (
    <div className="ada-stagger space-y-8 sm:space-y-10">
      {/* Back link */}
      <Link
        to="/app/athlete"
        className="inline-flex items-center gap-1.5 text-sm text-ada-muted transition-colors hover:text-ada-text"
      >
        <Icon name="chevron" size={16} className="rotate-180" />
        {t("Back to dashboard")}
      </Link>

      {/* Program header */}
      <HeroBanner photo="incline-press-tracking" alt={t("Incline dumbbell press with elbow and shoulder tracking")} position="50% 30%">
        <PageHeader
          eyebrow={t("Training program")}
          title={program.data.name}
          subtitle={
            <>
              {program.data.goal ? enumLabel(program.data.goal) : "-"} ·{" "}
              {t("{n} weeks", { n: program.data.duration_weeks ?? "-" })} ·{" "}
              {t("{n} days/week", { n: program.data.days_per_week ?? "-" })}
            </>
          }
        />
      </HeroBanner>

      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={program.data.status === "active" ? "success" : program.data.status === "draft" ? "teal" : "neutral"}>
          {enumLabel(program.data.status)}
        </Badge>
        {program.data.is_template ? <Badge>{t("Draft template")}</Badge> : null}
        <Link to={`/app/program-builder/${program.data.id}`}>
          <Button variant="ghost">{t("Edit program")}</Button>
        </Link>
        <Link to={`/app/programs?assign=${program.data.id}`}>
          <Button variant="subtle">{t("Assign program")}</Button>
        </Link>
      </div>

      <Link
        to="/app/workout"
        className="block rounded-[var(--radius-card)] border border-ada-teal/20 bg-ada-teal/[0.06] p-5 transition-all duration-300 hover:-translate-y-0.5 hover:border-ada-teal/40"
      >
        <div className="font-semibold text-ada-text">{t("Today's workout")}</div>
        <p className="mt-1 text-sm text-ada-muted">
          {t("Log your sets and track exercise completion.")}
        </p>
        <span className="mt-2 inline-block text-xs text-ada-teal">{t("Start workout")} <span className="inline-block rtl:-scale-x-100">→</span></span>
      </Link>

      {/* Days */}
      {days.data?.length ? (
        <div className="space-y-4">
          {days.data.map(({ day, blocks }) => (
            <Card key={day.id}>
              <SectionTitle hint={<Badge tone="teal">{t("Day {n}", { n: day.day_number })}</Badge>}>
                {day.name ?? t("Day {n}", { n: day.day_number })}
              </SectionTitle>
              {day.focus ? (
                <p className="mb-3 text-xs text-ada-muted capitalize">
                  {t("Focus:")} {enumLabel(day.focus)}
                </p>
              ) : null}

              {blocks.length ? (
                <ul className="divide-y divide-white/[0.05]">
                  {blocks.map((block) => {
                    const hasDetails = block.exercise !== null;
                    const missingContent =
                      hasDetails &&
                      (!block.exercise!.instructions ||
                       !block.exercise!.image_url ||
                       !block.exercise!.video_demo_url ||
                       !block.exercise!.common_mistakes ||
                       !block.exercise!.coach_note);

                    const names = exerciseNames(block.exercise_name, block.exercise?.name_ar);
                    return (
                      <li key={block.id}>
                        <button
                          onClick={() => {
                            setSelectedBlock(block);
                            setSelectedExercise(block.exercise);
                          }}
                          className="flex w-full items-center justify-between gap-3 py-3 text-start hover:bg-white/[0.045] -mx-2 px-3 rounded-2xl transition-colors"
                        >
                          <div className="min-w-0 flex-1">
                            <div className="font-semibold text-ada-text">
                              {names.primary}
                            </div>
                            {names.secondary ? (
                              <div className="text-sm text-ada-teal" dir="ltr">
                                {names.secondary}
                              </div>
                            ) : null}
                            {missingContent ? (
                              <span className="text-xs text-amber-400/70">
                                {t("Coach content coming soon")}
                              </span>
                            ) : null}
                          </div>
                          <div className="text-end font-mono-num text-sm text-ada-muted">
                            <div dir="ltr">{block.sets ?? "-"} × {block.reps ?? "-"}</div>
                            {block.rest_seconds ? (
                              <div className="text-xs">{t("{n}s rest", { n: block.rest_seconds })}</div>
                            ) : null}
                          </div>
                          <svg
                            width="18"
                            height="18"
                            viewBox="0 0 24 24"
                            fill="none"
                            stroke="currentColor"
                            strokeWidth="2"
                            className="shrink-0 text-ada-muted rtl:-scale-x-100"
                          >
                            <path d="M9 18l6-6-6-6" />
                          </svg>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              ) : (
                <p className="text-sm text-ada-muted">{t("No exercises assigned")}</p>
              )}
            </Card>
          ))}
        </div>
      ) : (
        <EmptyState
          title={t("No training days")}
          description={t("This training program has no days configured yet.")}
          icon={<Icon name="layers" size={20} />}
        />
      )}

      {/* Exercise detail modal */}
      {selectedBlock ? (
        <ExerciseDetail
          block={selectedBlock}
          exercise={selectedExercise}
          onClose={() => {
            setSelectedBlock(null);
            setSelectedExercise(null);
          }}
        />
      ) : null}
    </div>
  );
}
