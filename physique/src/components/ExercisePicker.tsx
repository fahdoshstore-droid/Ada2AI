import { useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { supabase } from "../lib/supabase";
import { Badge, Button, Card, ErrorState, LoadingState } from "./ui";
import { exerciseVisualPath } from "../lib/exerciseVisuals";
import { exerciseRegions, REGION_BY_ID, REGIONS, type MuscleRegion } from "../lib/muscles";
import type { ExerciseLibrary } from "../lib/types";
import { MuscleMap } from "./MuscleMap";

interface ExercisePickerProps {
  onPick: (exercise: ExerciseLibrary) => void;
}

export function ExercisePicker({ onPick }: ExercisePickerProps) {
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("all");
  const [region, setRegionState] = useState<MuscleRegion | null>(null);
  const [showMap, setShowMap] = useState(
    () => typeof window === "undefined" || window.matchMedia("(min-width: 640px)").matches,
  );
  const [showCreate, setShowCreate] = useState(false);
  const [newName, setNewName] = useState("");
  const [newArabic, setNewArabic] = useState("");
  const [newCategory, setNewCategory] = useState("compound");
  const [equipment, setEquipment] = useState("machine");
  const [muscleGroups, setMuscleGroups] = useState("");
  const [instructions, setInstructions] = useState("");
  const [mistakes, setMistakes] = useState("");
  const [coachNote, setCoachNote] = useState("");
  const [error, setError] = useState<string | null>(null);

  // On phones, fold the map away after a pick so the results are what the user sees.
  const setRegion = (next: MuscleRegion | null) => {
    setRegionState(next);
    if (next && typeof window !== "undefined" && window.matchMedia("(max-width: 639px)").matches) {
      setShowMap(false);
    }
  };

  const exercises = useQuery<ExerciseLibrary[]>({
    queryKey: ["exercise-library-picker"],
    queryFn: async () => {
      const { data, error } = await supabase
        .from("physique_exercise_library")
        .select("*")
        .order("name", { ascending: true });
      if (error) throw error;
      return data ?? [];
    },
  });

  // Muscle-map data: how many exercises train each region (derived, never stored).
  const regionCounts = useMemo(() => {
    const counts: Partial<Record<MuscleRegion, number>> = {};
    for (const exercise of exercises.data ?? []) {
      for (const r of exerciseRegions(exercise)) counts[r] = (counts[r] ?? 0) + 1;
    }
    return counts;
  }, [exercises.data]);
  const availableRegions = useMemo(
    () => new Set(REGIONS.filter((r) => (regionCounts[r.id] ?? 0) > 0).map((r) => r.id)),
    [regionCounts],
  );

  const filtered = useMemo(() => {
    const values = exercises.data ?? [];
    const term = search.trim().toLowerCase();
    return values.filter((exercise) => {
      const matchesSearch =
        !term ||
        exercise.name.toLowerCase().includes(term) ||
        (exercise.name_ar ?? "").toLowerCase().includes(term);
      const matchesCategory = category === "all" || exercise.category === category;
      const matchesRegion = !region || exerciseRegions(exercise).includes(region);
      return matchesSearch && matchesCategory && matchesRegion;
    });
  }, [category, exercises.data, region, search]);

  const createExercise = async () => {
    setError(null);
    const name = newName.trim();
    if (!name) return;
    const existing = (exercises.data ?? []).some(
      (exercise) => exercise.name.toLowerCase() === name.toLowerCase(),
    );
    if (existing) {
      setError("An exercise with that name already exists.");
      return;
    }
    const { error: insertError } = await supabase
      .from("physique_exercise_library")
      .insert({
        name,
        name_ar: newArabic.trim() || null,
        category: newCategory,
        equipment: equipment.trim() || null,
        muscle_groups: muscleGroups
          .split(",")
          .map((part) => part.trim())
          .filter(Boolean),
        instructions: instructions.trim() || null,
        common_mistakes: mistakes.trim() || null,
        coach_note: coachNote.trim() || null,
        is_cv_supported: false,
      });
    if (insertError) {
      setError("Could not create the exercise.");
      return;
    }
    setNewName("");
    setNewArabic("");
    setMuscleGroups("");
    setInstructions("");
    setMistakes("");
    setCoachNote("");
    setShowCreate(false);
    await qc.invalidateQueries({ queryKey: ["exercise-library-picker"] });
  };

  return (
    <Card>
      <div className="flex flex-wrap items-end gap-3">
        <label className="min-w-[240px] flex-1">
          <span className="ada-label">Search exercise</span>
          <input
            className="ada-input"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Machine Fly, Weighted Crunches…"
          />
        </label>
        <label className="block">
          <span className="ada-label">Category</span>
          <select className="ada-input" value={category} onChange={(event) => setCategory(event.target.value)}>
            <option value="all">All</option>
            <option value="compound">Compound</option>
            <option value="isolation">Isolation</option>
            <option value="accessory">Accessory</option>
            <option value="mobility">Mobility</option>
            <option value="cardio">Cardio</option>
          </select>
        </label>
        <Button variant="ghost" onClick={() => setShowCreate((value) => !value)}>
          Add new exercise
        </Button>
      </div>

      {/* ── Muscle map filter ── */}
      <div className="mt-4">
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setShowMap((value) => !value)}
            aria-expanded={showMap}
            className="inline-flex items-center gap-2 rounded-full bg-white/[0.04] px-3.5 py-1.5 text-xs font-medium text-ada-text-2 ada-hairline transition hover:bg-white/[0.08] hover:text-ada-text"
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
              <circle cx="12" cy="5" r="2.5" />
              <path d="M7 21v-7l-2-4 3-2h8l3 2-2 4v7M12 12v9" />
            </svg>
            Muscle map
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className={`transition-transform ${showMap ? "rotate-180" : ""}`} aria-hidden>
              <path d="M5.5 9 12 15.5 18.5 9" />
            </svg>
          </button>
          {region ? (
            <button
              type="button"
              onClick={() => setRegion(null)}
              className="inline-flex items-center gap-1.5 rounded-full bg-ada-teal/15 px-3 py-1.5 text-xs font-semibold text-ada-teal transition hover:bg-ada-teal/25"
              aria-label={`Clear ${REGION_BY_ID[region].label} filter`}
            >
              {REGION_BY_ID[region].label}
              <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden>
                <path d="M18 6 6 18M6 6l12 12" />
              </svg>
            </button>
          ) : null}
        </div>

        {showMap ? (
          <div className="mt-3 grid items-center gap-4 rounded-2xl bg-black/20 p-3 ada-hairline sm:grid-cols-[minmax(0,250px)_1fr] sm:p-4">
            <MuscleMap
              available={availableRegions}
              selected={region}
              onSelect={setRegion}
              counts={regionCounts}
              size="sm"
              className="mx-auto w-full max-w-[260px]"
            />
            {/* Text alternative: same filter as the map, easy to tap and keyboard-friendly */}
            <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter by muscle">
              {REGIONS.filter((r) => availableRegions.has(r.id)).map((r) => (
                <button
                  key={r.id}
                  type="button"
                  aria-pressed={region === r.id}
                  onClick={() => setRegion(region === r.id ? null : r.id)}
                  className={`rounded-full px-3 py-1.5 text-xs font-medium transition ${
                    region === r.id
                      ? "bg-ada-teal text-ada-navy"
                      : "bg-white/[0.05] text-ada-text-2 hover:bg-white/[0.09] hover:text-ada-text"
                  }`}
                >
                  {r.label}
                  <span className="ms-1.5 font-mono-num opacity-70">{regionCounts[r.id]}</span>
                </button>
              ))}
            </div>
          </div>
        ) : null}
      </div>

      {showCreate ? (
        <div className="mt-4 grid gap-3 rounded-lg border border-white/10 bg-ada-surface p-4 sm:grid-cols-2">
          <label>
            <span className="ada-label">Name</span>
            <input className="ada-input" value={newName} onChange={(event) => setNewName(event.target.value)} />
          </label>
          <label>
            <span className="ada-label">Arabic name</span>
            <input className="ada-input" value={newArabic} onChange={(event) => setNewArabic(event.target.value)} />
          </label>
          <label>
            <span className="ada-label">Category</span>
            <select className="ada-input" value={newCategory} onChange={(event) => setNewCategory(event.target.value)}>
              <option value="compound">compound</option>
              <option value="isolation">isolation</option>
              <option value="accessory">accessory</option>
              <option value="mobility">mobility</option>
              <option value="cardio">cardio</option>
            </select>
          </label>
          <label>
            <span className="ada-label">Equipment</span>
            <input className="ada-input" value={equipment} onChange={(event) => setEquipment(event.target.value)} />
          </label>
          <label className="sm:col-span-2">
            <span className="ada-label">Muscle groups</span>
            <input className="ada-input" value={muscleGroups} onChange={(event) => setMuscleGroups(event.target.value)} placeholder="chest, triceps" />
          </label>
          <label className="sm:col-span-2">
            <span className="ada-label">Instructions</span>
            <textarea className="ada-input" value={instructions} onChange={(event) => setInstructions(event.target.value)} />
          </label>
          <label className="sm:col-span-2">
            <span className="ada-label">Common mistakes</span>
            <textarea className="ada-input" value={mistakes} onChange={(event) => setMistakes(event.target.value)} />
          </label>
          <label className="sm:col-span-2">
            <span className="ada-label">Coach note</span>
            <textarea className="ada-input" value={coachNote} onChange={(event) => setCoachNote(event.target.value)} />
          </label>
          <div className="sm:col-span-2">
            <Button onClick={() => void createExercise()}>Save exercise</Button>
          </div>
        </div>
      ) : null}

      {error ? <div className="mt-3"><ErrorState message={error} /></div> : null}
      {exercises.isLoading ? (
        <LoadingState label="Loading exercise library" />
      ) : filtered.length === 0 ? (
        <div className="mt-4 rounded-xl border border-dashed border-white/10 p-6 text-center text-sm text-ada-muted">
          No exercises match these filters.
          {region ? (
            <button type="button" onClick={() => setRegion(null)} className="ms-2 font-medium text-ada-teal hover:underline">
              Clear muscle filter
            </button>
          ) : null}
        </div>
      ) : (
        <div className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {filtered.map((exercise) => {
            const visual = exerciseVisualPath(exercise.name);
            return (
              <button
                key={exercise.id}
                onClick={() => onPick(exercise)}
                className="flex items-center gap-3 rounded-lg border border-white/10 bg-ada-surface p-3 text-left transition hover:border-ada-teal/40"
              >
                {visual ? (
                  <img src={visual} alt={`${exercise.name} illustration`} className="h-14 w-20 shrink-0 rounded object-cover" loading="lazy" />
                ) : (
                  <div className="flex h-14 w-20 shrink-0 items-center justify-center rounded bg-ada-card text-xs text-ada-muted">
                    No image
                  </div>
                )}
                <div className="min-w-0">
                  <div className="truncate text-sm font-semibold text-ada-text">{exercise.name}</div>
                  {exercise.name_ar ? (
                    <div className="truncate text-xs text-ada-teal" dir="rtl">{exercise.name_ar}</div>
                  ) : null}
                  <div className="mt-1 flex flex-wrap gap-1">
                    {exercise.equipment ? <Badge tone="neutral">{exercise.equipment}</Badge> : null}
                    {exercise.muscle_groups?.slice(0, 2).map((group) => (
                      <Badge key={group} tone="neutral">{group}</Badge>
                    ))}
                  </div>
                </div>
              </button>
            );
          })}
        </div>
      )}
    </Card>
  );
}
