import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { ApiError } from "../../lib/api";
import {
  useCoachPlanRequests,
  useConfirmSubscription,
  useDecidePlanRequest,
  useMakeDraft,
  usePendingSubscriptions,
  usePlanDraft,
} from "../../hooks/usePlan";
import { Badge, Button, Card, EmptyState, ErrorState, LoadingState, PageHeader, SectionTitle } from "../../components/ui";
import { Icon } from "../../components/Icon";
import type { NutritionDraft, PlanUpdateRequest, TrainingDraft } from "../../lib/types";

const msg = (e: unknown) => (e instanceof ApiError || e instanceof Error ? e.message : "Something went wrong.");
const who = (x: { athlete?: { display_name: string | null } | null }) => x.athlete?.display_name?.trim() || "Athlete";
const TONE = { requested: "amber", draft_ready: "teal", applied: "success", rejected: "neutral" } as const;
const LABEL = { requested: "New", draft_ready: "Draft ready", applied: "Applied", rejected: "Rejected" } as const;

function TrainingView({ d }: { d: TrainingDraft }) {
  return (
    <div className="space-y-3">
      <div className="text-sm text-ada-text">{d.name} · {d.duration_weeks} weeks</div>
      {d.days.map((day) => (
        <div key={day.day_number} className="ada-inset rounded-2xl p-4">
          <div className="text-sm font-medium text-ada-text">{day.name}{day.focus ? <span className="text-ada-muted"> · {day.focus}</span> : null}</div>
          <ul className="mt-2 space-y-1 text-sm text-ada-text-2">
            {day.blocks.map((b, i) => (
              <li key={i} className="flex justify-between gap-3">
                <span className="min-w-0 truncate">{b.exercise_name}</span>
                <span className="shrink-0 font-mono-num text-xs text-ada-muted">{b.sets} × {b.reps} · RPE {b.rpe} · {b.rest_seconds}s</span>
              </li>
            ))}
          </ul>
        </div>
      ))}
      {d.rationale ? <p className="text-sm text-ada-text-2">{d.rationale}</p> : null}
    </div>
  );
}

function NutritionView({ d }: { d: NutritionDraft }) {
  const tiles: [string, string][] = [["Calories", `${d.calories_kcal} kcal`], ["Protein", `${d.protein_g} g`], ["Carbs", `${d.carbs_g} g`], ["Fat", `${d.fat_g} g`], ["Water", `${d.water_ml} ml`]];
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
        {tiles.map(([k, v]) => (
          <div key={k} className="ada-inset rounded-2xl p-3"><div className="text-xs text-ada-muted">{k}</div><div className="font-mono-num text-sm text-ada-text">{v}</div></div>
        ))}
      </div>
      {d.meal_timing_notes ? <p className="text-sm text-ada-text-2">{d.meal_timing_notes}</p> : null}
      {d.rationale ? <p className="text-sm text-ada-muted">{d.rationale}</p> : null}
    </div>
  );
}

function RequestDetail({ r }: { r: PlanUpdateRequest }) {
  const hasDraft = r.status === "draft_ready" || r.status === "applied";
  const draft = usePlanDraft(r.id, r.status === "draft_ready");
  const make = useMakeDraft();
  const decide = useDecidePlanRequest();
  const [note, setNote] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const open = r.status === "requested" || r.status === "draft_ready";
  const run = (fn: () => Promise<unknown>) => { setErr(null); fn().catch((e) => setErr(msg(e))); };

  return (
    <Card className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <div className="text-base font-semibold text-ada-text">{who(r)} · {r.kind === "training" ? "Training" : "Nutrition"} update</div>
          <div className="text-xs text-ada-muted">{new Date(r.created_at).toLocaleString()}</div>
        </div>
        <Badge tone={TONE[r.status]}>{LABEL[r.status]}</Badge>
      </div>
      <blockquote className="ada-inset rounded-2xl px-4 py-3 text-sm text-ada-text-2">{r.note}</blockquote>

      {r.status === "draft_ready" && draft.data ? (
        <div>
          <SectionTitle>AI draft (not applied yet)</SectionTitle>
          <div className="mt-3">
            {r.kind === "training" ? <TrainingView d={draft.data.draft as TrainingDraft} /> : <NutritionView d={draft.data.draft as NutritionDraft} />}
          </div>
        </div>
      ) : null}
      {r.status === "draft_ready" && draft.isLoading ? <LoadingState /> : null}
      {r.status === "rejected" && r.coach_note ? <p className="text-sm text-ada-text-2">Your note: {r.coach_note}</p> : null}
      {r.status === "applied" ? <p className="text-sm text-ada-text-2">Applied to the athlete's {r.kind === "training" ? "program" : "nutrition plan"}. Fine-tune it in {r.kind === "training" ? "Programs" : "Nutrition"}.</p> : null}

      {open ? (
        <div className="space-y-3">
          <label className="block text-xs text-ada-muted">Note to athlete (optional)
            <input value={note} onChange={(e) => setNote(e.target.value)} maxLength={1000} className="ada-inset mt-1 w-full rounded-xl px-3 py-2 text-sm text-ada-text" />
          </label>
          <div className="flex flex-wrap gap-2">
            <Button variant={hasDraft ? "ghost" : "primary"} loading={make.isPending} onClick={() => run(() => make.mutateAsync(r.id))}>
              <Icon name="sparkle" size={15} /> {r.status === "draft_ready" ? "Regenerate draft" : "Generate AI draft"}
            </Button>
            {r.status === "draft_ready" ? (
              <Button loading={decide.isPending} onClick={() => run(() => decide.mutateAsync({ id: r.id, approve: true, coach_note: note }))}>
                <Icon name="check" size={15} /> Approve &amp; apply
              </Button>
            ) : null}
            <Button variant="danger" loading={decide.isPending} onClick={() => run(() => decide.mutateAsync({ id: r.id, approve: false, coach_note: note }))}>Reject</Button>
          </div>
          <p className="text-xs text-ada-muted">Approving replaces the athlete's active {r.kind === "training" ? "program" : "nutrition plan"}; the previous one stays in their history.</p>
        </div>
      ) : null}
      {err ? <ErrorState message={err} /> : null}
    </Card>
  );
}

/** Coach: confirm subscription requests and review plan-update requests (AI draft -> approve). */
export function PlanRequests() {
  const subs = usePendingSubscriptions();
  const confirm = useConfirmSubscription();
  const reqs = useCoachPlanRequests();
  const [params] = useSearchParams();
  const [picked, setPicked] = useState<string | null>(params.get("id"));
  const [err, setErr] = useState<string | null>(null);
  const rows = reqs.data ?? [];
  const current = rows.find((x) => x.id === picked) ?? rows.find((x) => x.status === "requested" || x.status === "draft_ready") ?? rows[0];

  return (
    <div className="space-y-8">
      <PageHeader eyebrow="Packages" title="Plan requests" subtitle="Confirm subscriptions and handle training / nutrition update requests. The AI only drafts: you decide." />

      <section>
        <SectionTitle hint={subs.data?.length ? String(subs.data.length) : undefined}>Subscription requests</SectionTitle>
        {subs.isLoading ? <LoadingState /> : subs.data?.length ? (
          <ul className="mt-3 space-y-2">
            {subs.data.map((s) => (
              <li key={s.id} className="ada-glass flex flex-wrap items-center justify-between gap-3 rounded-2xl px-4 py-3 text-sm">
                <span className="min-w-0">
                  <span className="block font-medium text-ada-text">{who(s)}</span>
                  <span className="block text-xs text-ada-muted">{s.offer?.name ?? "Package"}{s.offer ? ` · ${s.offer.price_amount} ${s.offer.currency}` : ""}</span>
                </span>
                <Button className="py-2 text-sm" loading={confirm.isPending && confirm.variables === s.id}
                  onClick={() => { setErr(null); confirm.mutate(s.id, { onError: (e) => setErr(msg(e)) }); }}>Confirm</Button>
              </li>
            ))}
          </ul>
        ) : <p className="mt-3 text-sm text-ada-muted">No pending subscription requests.</p>}
        <p className="mt-2 text-xs text-ada-muted">No payment is collected in the app. Confirm once you have agreed terms with the athlete.</p>
        {err ? <div className="mt-3"><ErrorState message={err} /></div> : null}
      </section>

      <section>
        <SectionTitle>Update requests</SectionTitle>
        {reqs.isLoading ? <LoadingState /> : reqs.error ? <ErrorState message="Could not load requests." /> : rows.length === 0 ? (
          <div className="mt-3"><EmptyState title="No update requests" description="Subscribed athletes can ask for a training or nutrition update from their AI Coach page." icon={<Icon name="layers" size={22} />} /></div>
        ) : (
          <div className="mt-3 grid gap-6 lg:grid-cols-[300px_1fr]">
            <ul className="space-y-2">
              {rows.map((x) => (
                <li key={x.id}>
                  <button type="button" onClick={() => setPicked(x.id)}
                    className={`ada-glass flex w-full items-center justify-between gap-3 rounded-2xl px-4 py-3 text-left text-sm transition hover:bg-white/[0.06] ${current?.id === x.id ? "ring-1 ring-ada-teal/50" : ""}`}>
                    <span className="min-w-0">
                      <span className="block truncate font-medium text-ada-text">{who(x)}</span>
                      <span className="block truncate text-xs text-ada-muted">{x.kind === "training" ? "Training" : "Nutrition"} · {new Date(x.created_at).toLocaleDateString()}</span>
                    </span>
                    <span className="shrink-0 whitespace-nowrap"><Badge tone={TONE[x.status]}>{LABEL[x.status]}</Badge></span>
                  </button>
                </li>
              ))}
            </ul>
            <div className="min-w-0">{current ? <RequestDetail key={current.id + current.status} r={current} /> : null}</div>
          </div>
        )}
      </section>
    </div>
  );
}
