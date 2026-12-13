import type { ExerciseLibrary } from "./types";

/**
 * Canonical muscle regions used by the muscle map.
 * `physique_exercise_library.muscle_groups` is free text, so production holds
 * inconsistent spellings ("upper back" / "upper_back", "rear delts" / "rear_delts",
 * "delts", "shoulders", "abdominals", "back"…). Everything is normalised here,
 * in the UI layer only — the stored data is never rewritten.
 */
export type MuscleRegion =
  | "chest"
  | "front_delts"
  | "side_delts"
  | "rear_delts"
  | "biceps"
  | "triceps"
  | "forearms"
  | "abs"
  | "traps"
  | "lats"
  | "upper_back"
  | "lower_back"
  | "glutes"
  | "quads"
  | "hamstrings"
  | "calves";

export interface RegionMeta {
  id: MuscleRegion;
  label: string;
  labelAr: string;
  /** Which body view shows this region. */
  view: "front" | "back" | "both";
}

export const REGIONS: RegionMeta[] = [
  { id: "chest", label: "Chest", labelAr: "الصدر", view: "front" },
  { id: "front_delts", label: "Front delts", labelAr: "الكتف الأمامي", view: "front" },
  { id: "side_delts", label: "Side delts", labelAr: "الكتف الجانبي", view: "front" },
  { id: "rear_delts", label: "Rear delts", labelAr: "الكتف الخلفي", view: "back" },
  { id: "biceps", label: "Biceps", labelAr: "البايسبس", view: "front" },
  { id: "triceps", label: "Triceps", labelAr: "الترايسبس", view: "back" },
  { id: "forearms", label: "Forearms", labelAr: "الساعد", view: "both" },
  { id: "abs", label: "Abs", labelAr: "البطن", view: "front" },
  { id: "traps", label: "Traps", labelAr: "الترابيس", view: "back" },
  { id: "lats", label: "Lats", labelAr: "الظهر العريض", view: "back" },
  { id: "upper_back", label: "Upper back", labelAr: "أعلى الظهر", view: "back" },
  { id: "lower_back", label: "Lower back", labelAr: "أسفل الظهر", view: "back" },
  { id: "glutes", label: "Glutes", labelAr: "الأرداف", view: "back" },
  { id: "quads", label: "Quads", labelAr: "الفخذ الأمامي", view: "front" },
  { id: "hamstrings", label: "Hamstrings", labelAr: "الفخذ الخلفي", view: "back" },
  { id: "calves", label: "Calves", labelAr: "السمانة", view: "both" },
];

export const REGION_BY_ID: Record<MuscleRegion, RegionMeta> = Object.fromEntries(
  REGIONS.map((region) => [region.id, region]),
) as Record<MuscleRegion, RegionMeta>;

/** Raw (normalised-key) → regions. A generic term can cover several regions. */
const SYNONYMS: Record<string, MuscleRegion[]> = {
  chest: ["chest"],
  pecs: ["chest"],
  upper_chest: ["chest"],
  lower_chest: ["chest"],
  front_delts: ["front_delts"],
  front_delt: ["front_delts"],
  anterior_delts: ["front_delts"],
  lateral_delts: ["side_delts"],
  side_delts: ["side_delts"],
  rear_delts: ["rear_delts"],
  rear_delt: ["rear_delts"],
  posterior_delts: ["rear_delts"],
  delts: ["front_delts", "side_delts"],
  shoulders: ["front_delts", "side_delts"],
  biceps: ["biceps"],
  triceps: ["triceps"],
  forearms: ["forearms"],
  abs: ["abs"],
  abdominals: ["abs"],
  core: ["abs"],
  traps: ["traps"],
  trapezius: ["traps"],
  lats: ["lats"],
  upper_back: ["upper_back"],
  rhomboids: ["upper_back"],
  mid_back: ["upper_back"],
  back: ["lats", "upper_back", "lower_back"],
  lower_back: ["lower_back"],
  erectors: ["lower_back"],
  glutes: ["glutes"],
  quads: ["quads"],
  quadriceps: ["quads"],
  hamstrings: ["hamstrings"],
  calves: ["calves"],
};

/** "Upper Back" / "upper-back" / " upper_back " → "upper_back" */
export function normalizeMuscleKey(raw: string): string {
  return raw.trim().toLowerCase().replace(/[\s-]+/g, "_");
}

export function regionsForMuscle(raw: string): MuscleRegion[] {
  return SYNONYMS[normalizeMuscleKey(raw)] ?? [];
}

/** All regions an exercise trains (deduplicated, in stored order). */
export function exerciseRegions(exercise: Pick<ExerciseLibrary, "muscle_groups">): MuscleRegion[] {
  const out: MuscleRegion[] = [];
  for (const raw of exercise.muscle_groups ?? []) {
    for (const region of regionsForMuscle(raw)) {
      if (!out.includes(region)) out.push(region);
    }
  }
  return out;
}

/**
 * Primary = regions of the first listed muscle group (the library lists the
 * main mover first); secondary = everything else.
 */
export function splitPrimarySecondary(exercise: Pick<ExerciseLibrary, "muscle_groups">): {
  primary: MuscleRegion[];
  secondary: MuscleRegion[];
} {
  const groups = exercise.muscle_groups ?? [];
  const primary = groups.length ? regionsForMuscle(groups[0]) : [];
  const secondary = exerciseRegions(exercise).filter((region) => !primary.includes(region));
  return { primary, secondary };
}

/** Raw strings that the map cannot place (surfaced so gaps in the data are visible, never hidden). */
export function unmappedMuscles(exercise: Pick<ExerciseLibrary, "muscle_groups">): string[] {
  return (exercise.muscle_groups ?? []).filter((raw) => regionsForMuscle(raw).length === 0);
}
