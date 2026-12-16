import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { supabase } from "../lib/supabase";
import {
  activeProgramAssignment,
  dateKeyFromIso,
  latestWorkoutContext,
  localDateKey,
  workoutExercisesForDay,
  workoutStatusForAthlete,
  type WorkoutExerciseView,
  type WorkoutProgress,
} from "../lib/workout";
import type {
  Assignment,
  ExerciseLibrary,
  ProgramBlock,
  ProgramDay,
  WorkoutLog,
} from "../lib/types";

export interface CoachWorkoutSummary {
  athleteId: string;
  athleteName: string;
  programName: string;
  dayName: string;
  progress: WorkoutProgress;
  exercises: WorkoutExerciseView[];
  lastActivity: string | null;
}

interface AssignmentWithProgram extends Assignment {
  program: {
    id: string;
    name: string;
    goal: string | null;
    duration_weeks: number | null;
    days_per_week: number | null;
  } | null;
}

export function useCoachWorkoutSummaries(
  athleteIds: string[],
  athleteNames: Record<string, string>,
) {
  const assignments = useQuery<AssignmentWithProgram[]>({
    queryKey: ["coach-workout-assignments", athleteIds],
    enabled: athleteIds.length > 0,
    queryFn: async () => {
      const { data, error } = await supabase
        .from("physique_assignments")
        .select("*, program:physique_programs(id, name, goal, duration_weeks, days_per_week)")
        .in("athlete_id", athleteIds)
        .eq("assignment_type", "program")
        .eq("is_active", true);
      if (error) throw error;
      return (data ?? []) as unknown as AssignmentWithProgram[];
    },
  });

  const programIds = useMemo(
    () => [...new Set((assignments.data ?? []).map((a) => a.program_id).filter((id): id is string => !!id))],
    [assignments.data],
  );

  const programDays = useQuery<ProgramDay[]>({
    queryKey: ["coach-workout-days", programIds],
    enabled: programIds.length > 0,
    queryFn: async () => {
      const { data, error } = await supabase
        .from("physique_program_days")
        .select("*")
        .in("program_id", programIds)
        .order("day_number", { ascending: true });
      if (error) throw error;
      return (data ?? []) as ProgramDay[];
    },
  });

  const dayIds = useMemo(
    () => (programDays.data ?? []).map((day) => day.id),
    [programDays.data],
  );

  const programBlocks = useQuery<ProgramBlock[]>({
    queryKey: ["coach-workout-blocks", dayIds],
    enabled: dayIds.length > 0,
    queryFn: async () => {
      const { data, error } = await supabase
        .from("physique_program_blocks")
        .select("*")
        .in("day_id", dayIds)
        .order("order_index", { ascending: true });
      if (error) throw error;
      return (data ?? []) as ProgramBlock[];
    },
  });

  const exerciseIds = useMemo(
    () => [...new Set((programBlocks.data ?? []).map((block) => block.exercise_id).filter((id): id is string => !!id))],
    [programBlocks.data],
  );

  const exercises = useQuery<ExerciseLibrary[]>({
    queryKey: ["coach-workout-exercises", exerciseIds],
    enabled: exerciseIds.length > 0,
    queryFn: async () => {
      const { data, error } = await supabase
        .from("physique_exercise_library")
        .select("*")
        .in("id", exerciseIds);
      if (error) throw error;
      return (data ?? []) as ExerciseLibrary[];
    },
  });

  const workoutLogs = useQuery<WorkoutLog[]>({
    queryKey: ["coach-workout-logs", athleteIds, dayIds],
    enabled: athleteIds.length > 0 && dayIds.length > 0,
    queryFn: async () => {
      const { data, error } = await supabase
        .from("physique_workout_logs")
        .select("*")
        .in("athlete_id", athleteIds)
        .in("day_id", dayIds)
        .order("logged_at", { ascending: false });
      if (error) throw error;
      return (data ?? []) as WorkoutLog[];
    },
  });

  const summaries = useMemo<CoachWorkoutSummary[]>(() => {
    const exerciseMap = Object.fromEntries(
      (exercises.data ?? []).map((exercise) => [exercise.id, exercise]),
    );
    const todayKey = localDateKey();

    return athleteIds.map((athleteId) => {
      const assignment = activeProgramAssignment(
        (assignments.data ?? []).filter((item) => item.athlete_id === athleteId),
      );
      const days = (programDays.data ?? []).filter(
        (day) => day.program_id === assignment?.program_id,
      );
      const blocks = (programBlocks.data ?? []).filter((block) =>
        days.some((day) => day.id === block.day_id),
      );
      const context = assignment ? latestWorkoutContext(days, blocks, assignment) : null;
      const logsForAthlete = (workoutLogs.data ?? []).filter(
        (log) => log.athlete_id === athleteId,
      );
      const logsForWorkout = context
        ? logsForAthlete.filter(
            (log) =>
              log.day_id === context.day.id &&
              dateKeyFromIso(log.logged_at) === context.dateKey,
          )
        : [];
      const exerciseViews = context
        ? workoutExercisesForDay(blocks, context.day, logsForWorkout, exerciseMap)
        : [];
      const progress = workoutStatusForAthlete({
        exercises: exerciseViews,
        latestWorkoutDateKey: context?.dateKey ?? null,
        todayKey,
        hasLogs: logsForWorkout.length > 0,
      });
      return {
        athleteId,
        athleteName: athleteNames[athleteId] ?? "Athlete",
        programName: assignment?.program?.name ?? "No active program",
        dayName: context?.day.name ?? `Day ${context?.day.day_number ?? "—"}`,
        progress,
        exercises: exerciseViews,
        lastActivity: logsForAthlete[0]?.logged_at ?? null,
      };
    });
  }, [
    athleteIds,
    athleteNames,
    assignments.data,
    exercises.data,
    programBlocks.data,
    programDays.data,
    workoutLogs.data,
  ]);

  return {
    summaries,
    isLoading:
      assignments.isLoading ||
      programDays.isLoading ||
      programBlocks.isLoading ||
      exercises.isLoading ||
      workoutLogs.isLoading,
    isError:
      assignments.isError ||
      programDays.isError ||
      programBlocks.isError ||
      exercises.isError ||
      workoutLogs.isError,
  };
}
