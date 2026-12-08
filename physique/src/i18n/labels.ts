/**
 * Display labels for data values: enums, muscle groups, equipment, exercise and food names.
 * Values stay as stored in the database; only what the user sees is translated.
 */
import { getLang, t } from "./index";
import type { NutritionFood } from "../lib/nutrition";

/** English display text for stored enum / tag values. Arabic comes from ar.ts via t(). */
const EN: Record<string, string> = {
  // statuses
  draft: "Draft", submitted: "Submitted", reviewed: "Reviewed", pending: "Pending", accepted: "Accepted",
  rejected: "Rejected", cancelled: "Cancelled", active: "Active", completed: "Completed", paused: "Paused",
  archived: "Archived", assigned: "Assigned", skipped: "Skipped", missed: "Missed",
  NOT_STARTED: "Not started", IN_PROGRESS: "In progress", COMPLETED: "Completed", MISSED: "Missed",
  // goals / levels / roles
  hypertrophy: "Hypertrophy", strength: "Strength", fat_loss: "Fat loss", cut: "Cut", bulk: "Bulk",
  recomp: "Recomposition", maintenance: "Maintenance", contest_prep: "Contest prep", general_fitness: "General fitness",
  beginner: "Beginner", intermediate: "Intermediate", advanced: "Advanced", elite: "Elite",
  competitor: "Competitor", maintain: "Maintain", prep: "Contest prep", offseason: "Off-season",
  none: "None", classic_physique: "Classic Physique", mens_open: "Men's Open", mens_physique: "Men's Physique",
  "212": "212", bikini: "Bikini", figure: "Figure", womens_physique: "Women's Physique", wellness: "Wellness",
  athlete: "Athlete", coach: "Coach", admin: "Admin", male: "Male", female: "Female",
  // assignment types / billing
  program: "Program", workout: "Workout", nutrition: "Nutrition", exercise: "Exercise",
  month: "Month", quarter: "Quarter", year: "Year",
  // muscles
  chest: "Chest", upper_chest: "Upper chest", back: "Back", upper_back: "Upper back", lower_back: "Lower back",
  lats: "Lats", rhomboids: "Rhomboids", traps: "Traps", shoulders: "Shoulders", delts: "Delts",
  front_delts: "Front delts", lateral_delts: "Side delts", rear_delts: "Rear delts", biceps: "Biceps",
  triceps: "Triceps", forearms: "Forearms", quads: "Quads", hamstrings: "Hamstrings", glutes: "Glutes",
  calves: "Calves", abdominals: "Abs", abs: "Abs", core: "Core", legs: "Legs", arms: "Arms", full_body: "Full body",
  // equipment
  barbell: "Barbell", dumbbell: "Dumbbell", dumbbells: "Dumbbells", cable: "Cable", machine: "Machine",
  bodyweight: "Bodyweight", ez_bar: "EZ bar", smith_machine: "Smith machine", kettlebell: "Kettlebell", band: "Band",
  // food categories / units
  protein: "Protein", carb: "Carbs", vegetable: "Vegetables", supplement: "Supplements",
  g: "g", serving: "serving", ml: "ml", piece: "piece",
};

function key(value: string): string {
  return value.trim().toLowerCase().replace(/[\s-]+/g, "_");
}

function humanize(value: string): string {
  const s = value.replace(/[_-]+/g, " ").trim();
  return s.charAt(0).toUpperCase() + s.slice(1);
}

/** Label for one stored value ("front_delts", "machine or cable", "IN_PROGRESS"…). */
export function enumLabel(value: string | null | undefined): string {
  if (!value) return "";
  if (value in EN) return t(EN[value]);
  const k = key(value);
  if (k in EN) return t(EN[k]);
  // compound values such as "barbell or dumbbell"
  if (/\bor\b/.test(value)) return value.split(/\s+or\s+/).map(enumLabel).join(t(" or "));
  return t(humanize(value));
}

/** Arabic names for exercises the library has no `name_ar` for (DB stays unchanged). */
const EXERCISE_AR: Record<string, string> = {
  "Barbell Squat": "سكوات بالبار",
  "Bench Press": "بنش برس بالبار",
  "Biceps Curl": "تمرين البايسبس",
  "Cable Row": "سحب أرضي بالكيبل",
  "D-Bar Lat Pulldown": "سحب أمامي بالمقبض D",
  "Deadlift": "رفعة ميتة",
  "Hack Squat": "هاك سكوات",
  "Hip Thrust": "دفع الورك",
  "Incline Dumbbell Bench Press": "صدر علوي بالدامبل",
  "Lat Pulldown": "سحب أمامي",
  "Lateral Raise": "رفرفة جانبي",
  "Leg Press": "دفع الأرجل",
  "Machine Fly": "تفتيح بالجهاز",
  "Machine Preacher Curl": "بايسبس تركيز بالجهاز",
  "Machine Shrug": "ترابيس بالجهاز",
  "One-Arm Dumbbell Overhead Triceps Extension": "ترايسبس خلف الرأس بالدامبل بيد واحدة",
  "One-Arm High Row": "سحب علوي بيد واحدة",
  "Pull-up": "عقلة",
  "Rear Delt Machine": "أكتاف خلفي بالجهاز",
  "Romanian Deadlift": "رفعة ميتة رومانية",
  "Seated Alternating Dumbbell Curl": "بايسبس بالدامبل جالس بالتبادل",
  "Shoulder Press": "ضغط أكتاف",
  "Smith Machine Flat Bench Press": "صدر مستوٍ بجهاز سميث",
  "Smith Machine Shoulder Press": "ضغط أكتاف بجهاز سميث",
  "Triceps Pushdown": "ترايسبس سحب بالكيبل",
  "Walking Lunges": "طعن بالمشي",
  "Weighted Crunches": "بطن بالأوزان",
};

/**
 * Exercise name in the current language. In Arabic the Arabic name leads and the
 * English name follows as a secondary line (coaches and athletes know both).
 */
export function exerciseNames(name: string, nameAr?: string | null): { primary: string; secondary: string | null } {
  if (getLang() !== "ar") return { primary: name, secondary: null };
  const ar = nameAr?.trim() || EXERCISE_AR[name];
  return ar ? { primary: ar, secondary: name } : { primary: name, secondary: null };
}

export function exerciseName(name: string, nameAr?: string | null): string {
  return exerciseNames(name, nameAr).primary;
}

export function foodName(food: Pick<NutritionFood, "name" | "nameAr">): string {
  return getLang() === "ar" ? food.nameAr : food.name;
}

/** Progress-photo angle label. */
export function photoLabel(label: string): string {
  const map: Record<string, string> = { front: "Front view", side: "Side view", back: "Back view" };
  return t(map[label] ?? "Photo");
}
