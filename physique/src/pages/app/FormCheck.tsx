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
import type {
  AnalysisFinding,
  SignUploadResponse,
  SignedUrlResponse,
  VideoAnalysis,
} from "../../lib/types";

const MAX_MB = 120;
const MAX_SECONDS = 60;
const BUCKET = "physique-videos";
const CONF_TONE = { high: "success", medium: "amber", low: "neutral" } as const;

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

function useSignedUrl(path: string | null) {
  return useQuery<string>({
    queryKey: ["analysis-media", path],
    enabled: !!path,
    staleTime: 5 * 60 * 1000,
    queryFn: async () =>
      (await api.post<SignedUrlResponse>("/uploads/signed-url", { bucket: BUCKET, path })).signed_url,
  });
}

function FindingRow({ f }: { f: AnalysisFinding }) {
  const tone =
    f.severity === "good" ? "text-ada-success" : f.severity === "fix" ? "text-ada-amber" : "text-ada-text-2";
  return (
    <li className="flex gap-3">
      <Icon name={f.severity === "good" ? "check" : f.severity === "fix" ? "target" : "alert"} size={18} className={`mt-0.5 shrink-0 ${tone}`} />
      <div className="min-w-0">
        <p className="text-sm font-medium text-ada-text">{f.title}</p>
        <p className="text-sm text-ada-text-2">{f.detail}</p>
        {f.detail_ar ? (
          <p dir="rtl" lang="ar" className="mt-1 text-sm text-ada-muted">
            {f.title_ar} — {f.detail_ar}
          </p>
        ) : null}
      </div>
    </li>
  );
}

function AnalysisResult({ a }: { a: VideoAnalysis }) {
  const video = useSignedUrl(a.annotated_video_path);
  const image = useSignedUrl(a.report_image_path);
  const r = a.report;
  if (!r) return null;
  const fixes = r.findings.filter((f) => f.severity === "fix");
  const goods = r.findings.filter((f) => f.severity === "good");
  const notes = [...r.findings.filter((f) => f.severity === "info"), ...r.quality_notes];
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={CONF_TONE[r.quality.confidence]}>Confidence: {r.quality.confidence}</Badge>
        <Badge>{r.reps.length} reps</Badge>
        {a.load_kg != null ? <Badge>{a.load_kg} kg</Badge> : null}
        {r.quality.scale === "relative" ? <Badge tone="amber">No height on profile — lengths are relative</Badge> : null}
      </div>

      {r.status === "insufficient" ? (
        <ErrorState message="Not enough reliable data for a form verdict. Film from the side, full body in frame, with 2–6 clean reps." />
      ) : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <SectionTitle>Annotated video</SectionTitle>
          {video.isLoading ? (
            <LoadingState />
          ) : video.data ? (
            <video src={video.data} controls playsInline preload="metadata" className="mt-3 w-full rounded-2xl bg-black" />
          ) : (
            <p className="mt-3 text-sm text-ada-muted">Video unavailable.</p>
          )}
        </Card>
        <Card>
          <SectionTitle>Report</SectionTitle>
          {image.isLoading ? (
            <LoadingState />
          ) : image.data ? (
            <img src={image.data} alt="Form analysis report" className="mt-3 w-full rounded-2xl" />
          ) : (
            <p className="mt-3 text-sm text-ada-muted">Report image unavailable.</p>
          )}
        </Card>
      </div>

      {fixes.length + goods.length > 0 ? (
        <div className="grid gap-6 md:grid-cols-2">
          {fixes.length > 0 ? (
            <Card>
              <SectionTitle>Fix next</SectionTitle>
              <ul className="mt-3 space-y-4">{fixes.map((f) => <FindingRow key={f.key} f={f} />)}</ul>
            </Card>
          ) : null}
          {goods.length > 0 ? (
            <Card>
              <SectionTitle>Working well</SectionTitle>
              <ul className="mt-3 space-y-4">{goods.map((f) => <FindingRow key={f.key} f={f} />)}</ul>
            </Card>
          ) : null}
        </div>
      ) : null}

      {notes.length > 0 ? (
        <Card>
          <SectionTitle>Notes</SectionTitle>
          <ul className="mt-3 space-y-4">{notes.map((f) => <FindingRow key={f.key} f={f} />)}</ul>
        </Card>
      ) : null}

      {r.reps.length > 0 ? (
        <Card>
          <SectionTitle>Reps</SectionTitle>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full min-w-[420px] text-sm">
              <thead className="text-left text-xs uppercase tracking-wide text-ada-muted">
                <tr><th className="py-2">#</th><th>Hinge</th><th>Knee bend</th><th>Down</th><th>Up</th></tr>
              </thead>
              <tbody className="font-mono-num text-ada-text">
                {r.reps.map((p) => (
                  <tr key={p.index} className="border-t border-white/5">
                    <td className="py-2">{p.index}</td><td>{p.hinge_deg}°</td><td>{p.knee_bottom_deg}°</td>
                    <td>{p.down_s}s</td><td>{p.up_s}s</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      ) : null}

      <p className="text-xs text-ada-muted">
        {r.disclaimer}
        {r.disclaimer_ar ? <span dir="rtl" lang="ar" className="mt-1 block">{r.disclaimer_ar}</span> : null}
      </p>
    </div>
  );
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
      if (!up.ok) throw new Error(`Video upload failed (${up.status})`);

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
        <SectionTitle>New analysis</SectionTitle>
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
            <Icon name="scan" size={16} /> Analyse
          </Button>
        </form>
        <p className="mt-3 text-xs text-ada-muted">
          Movement: Romanian deadlift. Keep your whole body in frame, camera at hip height and still, 2–6 reps.
        </p>
        {phase === "uploading" ? <p className="mt-3 flex items-center gap-2 text-sm text-ada-text-2"><Spinner size={16} /> Uploading video…</p> : null}
        {phase === "analyzing" ? <p className="mt-3 flex items-center gap-2 text-sm text-ada-text-2"><Spinner size={16} /> Analysing — this takes about a minute. Keep this page open.</p> : null}
        {formError ? <div className="mt-3"><ErrorState message={formError} /></div> : null}
      </Card>

      {current?.status === "done" ? <AnalysisResult a={current} /> : null}
      {current?.status === "failed" ? <ErrorState message={current.error ?? "The analysis failed."} /> : null}

      <section>
        <SectionTitle>History</SectionTitle>
        {list.isLoading ? (
          <LoadingState />
        ) : list.error ? (
          <ErrorState message="Could not load your analyses." />
        ) : rows.length === 0 ? (
          <div className="mt-3">
            <EmptyState title="No analyses yet" description="Upload your first set above." icon={<Icon name="video" size={22} />} />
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
                      {x.status === "done" ? `${x.report?.reps.length ?? 0} reps` : x.status}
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
