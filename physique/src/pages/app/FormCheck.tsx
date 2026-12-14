import { useRef, useState } from "react";
import { Navigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "../../lib/api";
import { supabase } from "../../lib/supabase";
import { useAuth } from "../../hooks/useAuth";
import { useAthleteProfile } from "../../hooks/useProfile";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  SectionTitle,
  Spinner,
} from "../../components/ui";
import { Icon } from "../../components/Icon";
import { HeroBanner } from "../../components/Media";
import type { SignUploadResponse, VideoAnalysis } from "../../lib/types";
import { AnalysisResult, BUCKET } from "../../components/AnalysisResult";

const MAX_MB = 120;
const MAX_SECONDS = 60;
/** Best-effort duration probe. Some browsers can't decode phone codecs (e.g. HEVC),
 *  so an unreadable file is not an error here: the server enforces the limit. */
function readDuration(file: File): Promise<number | null> {
  return new Promise((resolve) => {
    const url = URL.createObjectURL(file);
    const v = document.createElement("video");
    const done = (d: number | null) => {
      clearTimeout(timer);
      URL.revokeObjectURL(url);
      resolve(d);
    };
    const timer = setTimeout(() => done(null), 4000);
    v.preload = "metadata";
    v.onloadedmetadata = () => done(Number.isFinite(v.duration) ? v.duration : null);
    v.onerror = () => done(null);
    v.src = url;
  });
}

type Phase = "idle" | "uploading" | "analyzing";

export function FormCheck() {
  const { userId } = useAuth();
  const qc = useQueryClient();
  const { data: profile, isLoading: profileLoading } = useAthleteProfile();
  const fileRef = useRef<File | null>(null);
  const [fileName, setFileName] = useState("");
  const [load, setLoad] = useState("");
  const [phase, setPhase] = useState<Phase>("idle");
  const [formError, setFormError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);

  const list = useQuery<VideoAnalysis[]>({
    queryKey: ["video-analyses", userId],
    enabled: !!userId,
    queryFn: async () => {
      const { data, error } = await supabase
        .from("physique_video_analyses")
        .select("*")
        .eq("athlete_id", userId!)
        .order("created_at", { ascending: false })
        .limit(20);
      if (error) throw error;
      return (data ?? []) as VideoAnalysis[];
    },
    refetchInterval: (q) =>
      (q.state.data ?? []).some((x) => x.status === "queued" || x.status === "processing") ? 5000 : false,
  });

  if (!profileLoading && !profile) return <Navigate to="/onboard" replace />;

  const submit = useMutation<VideoAnalysis, Error, void>({
    mutationFn: async () => {
      const file = fileRef.current;
      if (!file) throw new Error("Choose a video first.");
      if (file.size > MAX_MB * 1024 * 1024) throw new Error(`Video is larger than ${MAX_MB} MB.`);
      const dur = await readDuration(file);
      if (dur !== null && dur > MAX_SECONDS) throw new Error(`Video must be ${MAX_SECONDS} seconds or shorter.`);
      const kg = load.trim() === "" ? null : Number(load);
      if (kg !== null && (!Number.isFinite(kg) || kg < 0 || kg > 1000)) throw new Error("Enter a valid weight in kg.");

      setPhase("uploading");
      const ext = (file.name.split(".").pop() || "mp4").toLowerCase();
      const contentType = file.type || "video/mp4";
      const { path, signed_url } = await api.post<SignUploadResponse>("/uploads/sign", {
        bucket: BUCKET,
        ext,
        content_type: contentType,
        label: "form-check",
      });
      const up = await fetch(signed_url, { method: "PUT", body: file, headers: { "Content-Type": contentType } });
      if (!up.ok) throw new Error("Video upload failed. Check your connection and try again.");

      const row = await api.post<VideoAnalysis>("/analysis", {
        video_path: path,
        movement: "romanian_deadlift",
        load_kg: kg,
      });
      setPhase("analyzing");
      setSelected(row.id);
      void qc.invalidateQueries({ queryKey: ["video-analyses", userId] });
      return api.post<VideoAnalysis>(`/analysis/${row.id}/run`);
    },
    onSuccess: (row) => {
      setSelected(row.id);
      fileRef.current = null;
      setFileName("");
      setLoad("");
    },
    onError: (e) => setFormError(e instanceof ApiError || e instanceof Error ? e.message : "Something went wrong."),
    onSettled: () => {
      setPhase("idle");
      void qc.invalidateQueries({ queryKey: ["video-analyses", userId] });
    },
  });

  const rows = list.data ?? [];
  const current = rows.find((x) => x.id === selected) ?? (phase === "idle" ? rows.find((x) => x.status === "done") : undefined);
  const busy = phase !== "idle";

  return (
    <div className="space-y-8">
      <HeroBanner photo="squat-tracking" alt="Athlete with joint-angle tracking overlay" position="60% 40%">
        <PageHeader
          eyebrow="AI · Form check"
          title="Form check"
          subtitle="Film one set from the side and get an annotated video plus a report. Romanian deadlift for now."
        />
      </HeroBanner>

      <Card>
        <SectionTitle>New form check</SectionTitle>
        <form
          className="mt-4 grid gap-4 sm:grid-cols-[1fr_160px_auto] sm:items-end"
          onSubmit={(e) => {
            e.preventDefault();
            setFormError(null);
            submit.mutate();
          }}
        >
          <label className="block">
            <span className="text-xs text-ada-muted">Video (side view, ≤ {MAX_SECONDS}s, ≤ {MAX_MB} MB)</span>
            <input
              type="file"
              accept="video/mp4,video/quicktime,video/webm,video/x-m4v"
              disabled={busy}
              onChange={(e) => {
                fileRef.current = e.target.files?.[0] ?? null;
                setFileName(fileRef.current?.name ?? "");
                setFormError(null);
              }}
              className="mt-1 block w-full text-sm text-ada-text-2 file:mr-3 file:rounded-full file:border-0 file:bg-white/[0.06] file:px-4 file:py-2 file:text-sm file:text-ada-text"
            />
          </label>
          <label className="block">
            <span className="text-xs text-ada-muted">Weight (kg, optional)</span>
            <input
              inputMode="decimal"
              value={load}
              disabled={busy}
              onChange={(e) => setLoad(e.target.value)}
              className="ada-inset mt-1 w-full rounded-xl px-3 py-2 text-sm text-ada-text"
              placeholder="e.g. 80"
            />
          </label>
          <Button type="submit" loading={busy} disabled={!fileName || busy}>
            <Icon name="scan" size={16} /> Check my form
          </Button>
        </form>
        <p className="mt-3 text-xs text-ada-muted">
          Movement: Romanian deadlift. Keep your whole body in frame, camera at hip height and still, 2–6 reps.
        </p>
        {phase === "uploading" ? <p className="mt-3 flex items-center gap-2 text-sm text-ada-text-2"><Spinner size={16} /> Uploading video…</p> : null}
        {phase === "analyzing" ? <p className="mt-3 flex items-center gap-2 text-sm text-ada-text-2"><Spinner size={16} /> Checking your set — this takes about a minute. Keep this page open.</p> : null}
        {formError ? <div className="mt-3"><ErrorState message={formError} /></div> : null}
      </Card>

      {current?.status === "done" ? <AnalysisResult a={current} /> : null}
      {current?.status === "failed" ? <ErrorState message={current.error ?? "The form check failed."} /> : null}

      <section>
        <SectionTitle>History</SectionTitle>
        {list.isLoading ? (
          <LoadingState />
        ) : list.error ? (
          <ErrorState message="Could not load your form checks." />
        ) : rows.length === 0 ? (
          <div className="mt-3">
            <EmptyState title="No form checks yet" description="Upload your first set above." icon={<Icon name="video" size={22} />} />
          </div>
        ) : (
          <ul className="mt-3 space-y-2">
            {rows.map((x) => (
              <li key={x.id}>
                <button
                  type="button"
                  onClick={() => setSelected(x.id)}
                  className={`ada-glass flex w-full items-center justify-between gap-3 rounded-2xl px-4 py-3 text-left text-sm transition hover:bg-white/[0.06] ${selected === x.id ? "ring-1 ring-ada-teal/50" : ""}`}
                >
                  <span className="min-w-0 text-ada-text">
                    Romanian deadlift{x.load_kg != null ? ` · ${x.load_kg} kg` : ""}
                    <span className="ml-2 text-ada-muted">{new Date(x.created_at).toLocaleDateString()}</span>
                  </span>
                  <span className="shrink-0 whitespace-nowrap">
                    <Badge tone={x.status === "done" ? "success" : x.status === "failed" ? "amber" : "teal"}>
                      {x.status === "done" ? `${x.report?.reps.length ?? 0} reps` : x.status === "failed" ? "Failed" : "Checking…"}
                    </Badge>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
