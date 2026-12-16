import { useState } from "react";
import { Navigate, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "../../lib/api";
import { supabase } from "../../lib/supabase";
import { useAuth } from "../../hooks/useAuth";
import { useCoachProfile } from "../../hooks/useProfile";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  LoadingState,
  SectionTitle,
} from "../../components/ui";
import type {
  ExperienceLevel,
  GeneratedDay,
  ProgramGenerateResponse,
  ProgramFocus,
} from "../../lib/types";
import { useNavigate } from "react-router-dom";

const GOALS = ["bulk", "cut", "recomp", "prep", "maintain", "offseason"] as const;
const EXPERIENCE: ExperienceLevel[] = ["beginner", "intermediate", "advanced", "competitor"];
const FOCUS_SET: ReadonlySet<string> = new Set([
  "push",
  "pull",
  "legs",
  "upper",
  "lower",
  "full_body",
  "rest",
  "cardio",
  "custom",
]);

const toList = (raw: string): string[] =>
  raw
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);

const normalizeFocus = (raw: string): ProgramFocus => {
  const key = raw.toLowerCase().replace(/\s+/g, "_");
  return FOCUS_SET.has(key) ? (key as ProgramFocus) : "custom";
};

interface RosterItem {
  athlete_id: string;
  athlete: { display_name: string | null } | null;
}

interface ProgramAssignmentRow {
  athlete_id: string;
  program: { id: string; name: string }[];
}

export function Programs() {
  const { userId } = useAuth();
  const qc = useQueryClient();
  const { data: profile, isLoading } = useCoachProfile();

  const [athleteId, setAthleteId] = useState("");
  const [goal, setGoal] = useState<(typeof GOALS)[number]>("bulk");
  const [experience, setExperience] = useState<ExperienceLevel>("intermediate");
  const [freq, setFreq] = useState("5");
  const [equipment, setEquipment] = useState("gym");
  const [weak, setWeak] = useState("");
  const [recovery, setRecovery] = useState("");
  const [searchParams] = useSearchParams();
  const [assignAthleteId, setAssignAthleteId] = useState(searchParams.get("athlete") ?? "");
  const [assignProgramId, setAssignProgramId] = useState<string | null>(searchParams.get("assign"));
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const navigate = useNavigate();

  const roster = useQuery<RosterItem[]>({
    queryKey: ["programs-roster", userId],
    enabled: !!userId,
    queryFn: async () => {
      const { data, error } = await supabase
        .from("physique_coach_athletes")
        .select("athlete_id, athlete:physique_athletes(display_name)")
        .eq("coach_id", userId!)
        .eq("status", "active")
        .order("started_at", { ascending: false });
      if (error) throw error;
      return (data ?? []) as unknown as RosterItem[];
    },
  });

  const programs = useQuery({
    queryKey: ["coach-programs", userId],
    enabled: !!userId,
    queryFn: async () => {
      const { data, error } = await supabase
        .from("physique_programs")
        .select("*")
        .eq("created_by", userId!)
        .order("created_at", { ascending: false });
      if (error) throw error;
      return data ?? [];
    },
  });

  const assignments = useQuery<ProgramAssignmentRow[]>({
    queryKey: ["program-assignments", userId],
    enabled: !!userId,
    queryFn: async () => {
      const { data, error } = await supabase
        .from("physique_assignments")
        .select("athlete_id, program:physique_programs(id, name)")
        .eq("coach_id", userId!)
        .eq("assignment_type", "program")
        .eq("is_active", true);
      if (error) throw error;
      return (data ?? []) as unknown as ProgramAssignmentRow[];
    },
  });

  const assignProgram = useMutation<void, Error, void>({
    mutationFn: async () => {
      if (!assignProgramId || !assignAthleteId) return;
      const { data: existing, error: existingError } = await supabase
        .from("physique_assignments")
        .select("id")
        .eq("athlete_id", assignAthleteId)
        .eq("assignment_type", "program")
        .eq("is_active", true);
      if (existingError) throw existingError;
      if (existing?.length) {
        const today = new Date().toISOString().slice(0, 10);
        const { error: archiveError } = await supabase
          .from("physique_assignments")
          .update({ is_active: false, ends_on: today })
          .in("id", existing.map((row) => row.id));
        if (archiveError) throw archiveError;
      }
      const { error } = await supabase.from("physique_assignments").insert({
        coach_id: userId,
        athlete_id: assignAthleteId,
        assignment_type: "program",
        program_id: assignProgramId,
        is_active: true,
      });
      if (error) throw error;
      await supabase.from("physique_programs").update({ status: "active" }).eq("id", assignProgramId);
    },
    onSuccess: () => {
      setAssignProgramId(null);
      setAssignAthleteId("");
      qc.invalidateQueries({ queryKey: ["program-assignments", userId] });
      qc.invalidateQueries({ queryKey: ["coach-programs", userId] });
    },
  });

  const generate = useMutation<ProgramGenerateResponse, ApiError, void>({
    mutationFn: () =>
      api.post<ProgramGenerateResponse>("/programs/generate", {
        athlete_id: athleteId,
        goal,
        experience_level: experience,
        equipment: toList(equipment),
        weak_body_parts: toList(weak),
        training_frequency: Number(freq) || 5,
        recovery_note: recovery || null,
      }),
  });

  const saveProgram = useMutation<void, Error, ProgramGenerateResponse>({
    mutationFn: async (res) => {
      // Insert program root.
      const { data: progRow, error: progErr } = await supabase
        .from("physique_programs")
        .insert({
          created_by: userId!,
          athlete_id: athleteId || null,
          name: res.name,
          goal: res.goal,
          duration_weeks: res.duration_weeks,
          days_per_week: res.days.length,
          is_template: !athleteId,
          status: "draft",
        })
        .select("id")
        .single();
      if (progErr) throw progErr;
      const programId = progRow.id;

      // Insert days + blocks.
      for (const day of res.days as GeneratedDay[]) {
        const { data: dayRow, error: dayErr } = await supabase
          .from("physique_program_days")
          .insert({
            program_id: programId,
            day_number: day.day_number,
            name: day.name,
            focus: normalizeFocus(day.focus),
          })
          .select("id")
          .single();
        if (dayErr) throw dayErr;

        if (day.blocks.length) {
          const blocks = day.blocks.map((b, i) => ({
            day_id: dayRow.id,
            exercise_name: b.exercise_name,
            order_index: i,
            sets: b.sets ?? null,
            reps: b.reps ?? null,
            rpe: b.rpe ?? null,
            rest_seconds: b.rest_seconds ?? null,
            tempo: b.tempo ?? null,
            technique_notes: b.technique_notes ?? null,
          }));
          const { error: blockErr } = await supabase
            .from("physique_program_blocks")
            .insert(blocks);
          if (blockErr) throw blockErr;
        }
      }
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["coach-programs", userId] }),
  });

  const duplicateProgram = useMutation<void, Error, string>({
    mutationFn: async (programId) => {
      const { data: program, error: programError } = await supabase
        .from("physique_programs")
        .select("*")
        .eq("id", programId)
        .single();
      if (programError) throw programError;
      const { data: copy, error: copyError } = await supabase
        .from("physique_programs")
        .insert({
          created_by: userId,
          name: `${program.name} (copy)`,
          description: program.description,
          goal: program.goal,
          duration_weeks: program.duration_weeks,
          days_per_week: program.days_per_week,
          is_template: true,
          status: "draft",
        })
        .select("id")
        .single();
      if (copyError) throw copyError;

      const { data: dayRows, error: dayError } = await supabase
        .from("physique_program_days")
        .select("*")
        .eq("program_id", programId)
        .order("day_number");
      if (dayError) throw dayError;
      for (const day of dayRows ?? []) {
        const { data: newDay, error: newDayError } = await supabase
          .from("physique_program_days")
          .insert({
            program_id: copy.id,
            day_number: day.day_number,
            name: day.name,
            focus: day.focus,
            notes: day.notes,
          })
          .select("id")
          .single();
        if (newDayError) throw newDayError;
        const { data: blocks, error: blockError } = await supabase
          .from("physique_program_blocks")
          .select("*")
          .eq("day_id", day.id)
          .order("order_index");
        if (blockError) throw blockError;
        if (blocks?.length) {
          const { error: insertBlocksError } = await supabase.from("physique_program_blocks").insert(
            blocks.map((block, index) => ({
              day_id: newDay.id,
              exercise_id: block.exercise_id,
              exercise_name: block.exercise_name,
              order_index: index,
              sets: block.sets,
              reps: block.reps,
              rpe: block.rpe,
              rest_seconds: block.rest_seconds,
              tempo: block.tempo,
              technique_notes: block.technique_notes,
            })),
          );
          if (insertBlocksError) throw insertBlocksError;
        }
      }
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["coach-programs", userId] }),
  });

  const archiveProgram = useMutation<void, Error, string>({
    mutationFn: async (programId) => {
      const { error } = await supabase.from("physique_programs").update({ status: "archived" }).eq("id", programId);
      if (error) throw error;
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["coach-programs", userId] }),
  });

  if (isLoading) return <LoadingState />;
  if (!profile) return <Navigate to="/onboard" replace />;

  const res = generate.data;
  const canGenerate = athleteId && !generate.isPending;
  const normalizedSearch = search.trim().toLowerCase();
  const visiblePrograms = (programs.data ?? []).filter((program) => {
    const matchesSearch = !normalizedSearch || program.name.toLowerCase().includes(normalizedSearch);
    const matchesStatus =
      statusFilter === "all" ||
      (statusFilter === "templates" && program.is_template) ||
      program.status === statusFilter;
    return matchesSearch && matchesStatus;
  });
  const activePrograms = visiblePrograms.filter((program) => program.status === "active");
  const draftPrograms = visiblePrograms.filter((program) => program.status === "draft");
  const archivedPrograms = visiblePrograms.filter((program) => program.status === "archived");

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Training programs · البرامج التدريبية</h1>
        <p className="mt-1 text-sm text-ada-muted">
          Generate a personalized training program, save it to your library, and assign it to a rostered athlete.
        </p>
      </div>

      <Card>
        <div className="flex flex-wrap items-end gap-3">
          <label className="min-w-[240px] flex-1">
            <span className="ada-label">Search program name</span>
            <input className="ada-input" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="3-Day Push Pull Legs…" />
          </label>
          <label>
            <span className="ada-label">Filter</span>
            <select className="ada-input" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option value="all">All</option>
              <option value="active">Active</option>
              <option value="draft">Draft</option>
              <option value="archived">Archived</option>
              <option value="templates">Templates</option>
            </select>
          </label>
          <Button variant="subtle" onClick={() => navigate("/app/program-builder/new")}>
            Create program
          </Button>
        </div>
      </Card>

      <Card>
        <SectionTitle>AI program generator · إنشاء برنامج تدريبي</SectionTitle>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (canGenerate) generate.mutate();
          }}
          className="grid gap-4 sm:grid-cols-2"
        >
          <label className="block sm:col-span-2">
            <span className="ada-label">Athlete</span>
            <select
              className="ada-input"
              value={athleteId}
              onChange={(e) => setAthleteId(e.target.value)}
              required
            >
              <option value="" disabled>
                Select an athlete from your roster
              </option>
              {roster.data?.map((r) => (
                <option key={r.athlete_id} value={r.athlete_id}>
                  {r.athlete?.display_name ?? r.athlete_id}
                </option>
              ))}
            </select>
          </label>

          <label className="block">
            <span className="ada-label">Goal</span>
            <select className="ada-input" value={goal} onChange={(e) => setGoal(e.target.value as (typeof GOALS)[number])}>
              {GOALS.map((g) => <option key={g} value={g}>{g}</option>)}
            </select>
          </label>

          <label className="block">
            <span className="ada-label">Experience</span>
            <select className="ada-input" value={experience} onChange={(e) => setExperience(e.target.value as ExperienceLevel)}>
              {EXPERIENCE.map((x) => <option key={x} value={x}>{x}</option>)}
            </select>
          </label>

          <label className="block">
            <span className="ada-label">Training days / week</span>
            <input type="number" min={2} max={7} className="ada-input" value={freq} onChange={(e) => setFreq(e.target.value)} />
          </label>

          <label className="block">
            <span className="ada-label">Equipment (comma separated)</span>
            <input className="ada-input" value={equipment} onChange={(e) => setEquipment(e.target.value)} />
          </label>

          <label className="block">
            <span className="ada-label">Weak body parts (comma separated)</span>
            <input className="ada-input" value={weak} onChange={(e) => setWeak(e.target.value)} placeholder="calves, side delts" />
          </label>

          <label className="block sm:col-span-2">
            <span className="ada-label">Recovery note (optional)</span>
            <input className="ada-input" value={recovery} onChange={(e) => setRecovery(e.target.value)} placeholder="Sleeping 6h, mild lower-back fatigue" />
          </label>

          <div className="sm:col-span-2">
            <Button type="submit" loading={generate.isPending} disabled={!canGenerate}>
              Generate training program
            </Button>
            {!roster.data?.length ? (
              <p className="mt-2 text-xs text-ada-muted">
                Assign at least one athlete to your roster before generating.
              </p>
            ) : null}
          </div>
        </form>

        {generate.error ? (
          <div className="mt-4">
            <ErrorState
              message={
                generate.error.status === 503
                  ? generate.error.message || "AI provider unavailable. Try again shortly."
                  : generate.error.message
              }
            />
          </div>
        ) : null}
      </Card>

      {/* ── Generated result ── */}
      {res ? (
        <Card glow>
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h3 className="text-xl font-bold text-ada-teal">{res.name}</h3>
              <p className="mt-1 text-sm text-ada-muted">
                {res.goal} · {res.duration_weeks} weeks · {res.days.length} training days ·{" "}
                <span className="text-ada-muted/70">{res.model}</span>
              </p>
            </div>
            <Button
              variant="subtle"
              loading={saveProgram.isPending}
              onClick={() => saveProgram.mutate(res)}
            >
              {saveProgram.isSuccess ? "Saved ✓" : "Save as program"}
            </Button>
          </div>

          {saveProgram.error ? <div className="mt-3"><ErrorState message={saveProgram.error.message} /></div> : null}

          <p className="mt-3 text-sm text-ada-text/80">{res.rationale}</p>

          <div className="mt-4 space-y-3">
            {res.days.map((day) => (
              <div key={day.day_number} className="rounded-lg border border-white/5 bg-ada-surface p-3">
                <div className="mb-2 flex items-center gap-2">
                  <Badge tone="teal">Day {day.day_number}</Badge>
                  <span className="font-semibold">{day.name}</span>
                  <span className="text-xs text-ada-muted">· {day.focus}</span>
                </div>
                <ul className="divide-y divide-white/5 text-sm">
                  {day.blocks.map((b, i) => (
                    <li key={i} className="flex flex-wrap items-center justify-between gap-2 py-1.5">
                      <span className="font-semibold text-ada-text">{b.exercise_name}</span>
                      <span className="font-mono-num text-ada-muted">
                        {b.sets} × {b.reps}
                        {b.rpe ? ` @ RPE ${b.rpe}` : ""}
                        {b.rest_seconds ? ` · ${b.rest_seconds}s rest` : ""}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </Card>
      ) : null}

      {/* ── Saved programs ── */}
      <Card>
        <SectionTitle hint="Independent programs">Program library · مكتبة البرامج</SectionTitle>
        {programs.isLoading ? (
          <LoadingState label="Loading programs…" />
        ) : visiblePrograms.length ? (
          <div className="space-y-6">
            {[
              { title: "Active programs · البرامج النشطة", rows: activePrograms },
              { title: "Templates · القوالب", rows: draftPrograms },
              { title: "Archived · المؤرشفة", rows: archivedPrograms },
            ].map(({ title, rows }) => rows.length ? (
              <div key={title}>
                <div className="mb-3 text-xs font-semibold uppercase tracking-wide text-ada-muted">{title}</div>
                <div className="grid gap-3 sm:grid-cols-2">
                  {rows.map((program) => {
              const assignedAthletes = (assignments.data ?? []).filter(
                (assignment) => assignment.program?.[0]?.id === program.id,
              );
              return (
                <div key={program.id} className="rounded-lg border border-white/10 bg-ada-surface p-4">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <div className="text-base font-semibold text-ada-text">{program.name}</div>
                      <div className="mt-1 text-xs text-ada-muted">
                        {program.goal ?? "—"} · {program.duration_weeks ?? "—"} weeks ·{" "}
                        {program.days_per_week ?? "—"} days/week
                      </div>
                      <div className="mt-2 text-xs text-ada-muted">
                        {assignedAthletes.length
                          ? `Assigned: ${assignedAthletes.map((row) => row.program?.[0]?.name ?? "Athlete").join(", ")}`
                          : "Not assigned"}
                      </div>
                    </div>
                    <Badge>{program.is_template ? "DRAFT TEMPLATE" : program.status.toUpperCase()}</Badge>
                  </div>
                  <div className="mt-3 flex flex-wrap gap-2">
                    <Button variant="ghost" onClick={() => navigate(`/app/program/${program.id}`)}>
                      Open
                    </Button>
                    <Button variant="ghost" onClick={() => navigate(`/app/program-builder/${program.id}`)}>
                      Edit
                    </Button>
                    <Button
                      variant="subtle"
                      onClick={() => {
                        setAssignProgramId(program.id);
                        setAssignAthleteId("");
                      }}
                    >
                      Assign
                    </Button>
                    <Button variant="ghost" onClick={() => duplicateProgram.mutate(program.id)}>
                      Duplicate
                    </Button>
                    {program.status !== "archived" ? (
                      <Button variant="ghost" onClick={() => archiveProgram.mutate(program.id)}>
                        Archive
                      </Button>
                    ) : null}
                  </div>
                </div>
              );
                  })}
                </div>
              </div>
            ) : null)}
          </div>
        ) : (
          <EmptyState
            title="No training programs yet · لا توجد برامج تدريبية"
            description="Generate a training program above and save it to build your library."
            icon="▤"
          />
        )}
      </Card>

      {assignProgramId ? (
        <Card>
          <SectionTitle>Assign training program · تعيين البرنامج التدريبي</SectionTitle>
          <div className="space-y-4">
            <label className="block">
              <span className="ada-label">Athlete</span>
              <select className="ada-input" value={assignAthleteId} onChange={(e) => setAssignAthleteId(e.target.value)}>
                <option value="" disabled>Select athlete</option>
                {roster.data?.map((row) => (
                  <option key={row.athlete_id} value={row.athlete_id}>
                    {row.athlete?.display_name ?? row.athlete_id}
                  </option>
                ))}
              </select>
            </label>
            <div className="flex flex-wrap gap-2">
              <Button variant="ghost" onClick={() => navigate(`/app/program/${assignProgramId}`)}>
                Preview program
              </Button>
              <Button variant="ghost" onClick={() => setAssignProgramId(null)}>
                Cancel
              </Button>
              <Button
                loading={assignProgram.isPending}
                disabled={!assignAthleteId}
                onClick={() => assignProgram.mutate()}
              >
                Assign program to athlete
              </Button>
            </div>
            {assignProgram.error ? <ErrorState message={assignProgram.error.message} /> : null}
          </div>
        </Card>
      ) : null}
    </div>
  );
}
