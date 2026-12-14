import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { Badge, Card, ErrorState, LoadingState, SectionTitle } from "./ui";
import { Icon } from "./Icon";
import type { AnalysisFinding, SignedUrlResponse, VideoAnalysis } from "../lib/types";

export const BUCKET = "physique-videos";
const CONF_TONE = { high: "success", medium: "amber", low: "neutral" } as const;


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

export function AnalysisResult({ a }: { a: VideoAnalysis }) {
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
        <Badge tone={CONF_TONE[r.quality.confidence]}>Reliability: {r.quality.confidence}</Badge>
        <Badge>{r.reps.length} reps</Badge>
        {a.load_kg != null ? <Badge>{a.load_kg} kg</Badge> : null}
        {r.quality.scale === "relative" ? <Badge tone="amber">Add your height to your profile to see distances in cm</Badge> : null}
      </div>

      {r.status === "insufficient" ? (
        <ErrorState message="We couldn't get a clear read on this set. Film from the side with your whole body in frame, and 2–6 clean reps." />
      ) : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <SectionTitle>Your video with guide lines</SectionTitle>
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
                <tr><th className="py-2">#</th><th>Hip bend</th><th>Knee bend</th><th>Down</th><th>Up</th></tr>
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

