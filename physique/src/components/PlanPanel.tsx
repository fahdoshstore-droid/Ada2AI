import { useState } from "react";
import { Link } from "react-router-dom";
import { ApiError } from "../lib/api";
import {
  useCancelPendingSubscription,
  useCoachOffers,
  useCreatePlanRequest,
  useMyActiveCoach,
  useMyPlanRequests,
  useMySubscription,
  useSubscribe,
} from "../hooks/usePlan";
import { Badge, Button, ErrorState } from "./ui";
import { Icon } from "./Icon";
import type { PlanUpdateKind, PlanUpdateStatus } from "../lib/types";

const INTERVAL: Record<string, string> = { month: "month", quarter: "quarter", year: "year" };
const STATUS_LABEL: Record<PlanUpdateStatus, { text: string; tone: "neutral" | "teal" | "amber" | "success" }> = {
  requested: { text: "Waiting for your coach", tone: "amber" },
  draft_ready: { text: "Coach is reviewing", tone: "teal" },
  applied: { text: "Applied", tone: "success" },
  rejected: { text: "Not approved", tone: "neutral" },
};
const msg = (e: unknown) => (e instanceof ApiError || e instanceof Error ? e.message : "Something went wrong.");

/** Subscription to the coach's package + requests to update the training program / nutrition plan. No payment. */
export function PlanPanel() {
  const coach = useMyActiveCoach();
  const coachId = coach.data?.coach_id;
  const offers = useCoachOffers(coachId);
  const sub = useMySubscription(coachId);
  const requests = useMyPlanRequests();
  const subscribe = useSubscribe();
  const cancel = useCancelPendingSubscription();
  const create = useCreatePlanRequest();
  const [open, setOpen] = useState(false);
  const [kind, setKind] = useState<PlanUpdateKind | null>(null);
  const [note, setNote] = useState("");
  const [err, setErr] = useState<string | null>(null);

  if (coach.isLoading) return null;
  const status = sub.data?.status;
  const active = status === "active";
  const summary = !coachId ? "Choose a coach to unlock packages" : active ? `Subscribed · ${sub.data?.offer?.name ?? "package"}` : status === "pending" ? "Subscription pending your coach's confirmation" : "Subscribe to a package";

  return (
    <section className="ada-glass rounded-[var(--radius-card)]">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left"
      >
        <span className="flex min-w-0 items-center gap-2 text-sm font-medium text-ada-text">
          <Icon name="layers" size={16} className="shrink-0 text-ada-teal" />
          <span className="truncate">Package &amp; plan updates</span>
          <span className="hidden truncate text-xs font-normal text-ada-muted sm:inline">· {summary}</span>
        </span>
        <Icon name="chevronDown" size={16} className={`shrink-0 text-ada-muted transition ${open ? "rotate-180" : ""}`} />
      </button>

      {open ? (
        <div className="max-h-[60vh] space-y-5 overflow-y-auto border-t border-white/[0.06] px-4 py-4">
          <p className="text-xs text-ada-muted sm:hidden">{summary}</p>
          {!coachId ? (
            <p className="text-sm text-ada-text-2">
              Packages belong to your coach. <Link to="/coaches" className="text-ada-teal hover:underline">Choose a coach</Link> first.
            </p>
          ) : (
            <>
              {/* ── subscription ── */}
              {active ? (
                <div className="flex items-center gap-2 text-sm text-ada-text-2">
                  <Badge tone="success">Active</Badge>
                  {sub.data?.offer?.name} with {coach.data?.name ?? "your coach"}
                </div>
              ) : status === "pending" ? (
                <div className="flex flex-wrap items-center gap-3 text-sm text-ada-text-2">
                  <Badge tone="amber">Pending</Badge>
                  <span>{sub.data?.offer?.name} · waiting for {coach.data?.name ?? "your coach"} to confirm.</span>
                  <Button variant="subtle" className="py-1.5 text-xs" loading={cancel.isPending} onClick={() => sub.data && cancel.mutate(sub.data.id)}>
                    Cancel request
                  </Button>
                </div>
              ) : offers.isLoading ? null : offers.data?.length ? (
                <ul className="grid gap-2 sm:grid-cols-2">
                  {offers.data.map((o) => (
                    <li key={o.id} className="ada-inset flex flex-col justify-between gap-3 rounded-2xl p-4">
                      <div>
                        <div className="text-sm font-semibold text-ada-text">{o.name}</div>
                        {o.description ? <p className="mt-1 text-xs text-ada-muted">{o.description}</p> : null}
                        <div className="mt-2 font-mono-num text-sm text-ada-teal">
                          {o.price_amount} {o.currency} <span className="text-xs text-ada-muted">/ {INTERVAL[o.billing_interval] ?? o.billing_interval}</span>
                        </div>
                      </div>
                      <Button className="py-2 text-sm" loading={subscribe.isPending && subscribe.variables === o.id} onClick={() => { setErr(null); subscribe.mutate(o.id, { onError: (e) => setErr(msg(e)) }); }}>
                        Request subscription
                      </Button>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-ada-text-2">{coach.data?.name ?? "Your coach"} has not published a package yet.</p>
              )}
              {status !== "active" ? <p className="text-xs text-ada-muted">No payment is taken here. Your coach confirms the subscription.</p> : null}
              {err ? <ErrorState message={err} /> : null}

              {/* ── plan updates ── */}
              {active ? (
                <div>
                  <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-ada-muted">Request an update</div>
                  {kind ? (
                    <form
                      className="space-y-3"
                      onSubmit={(e) => {
                        e.preventDefault();
                        setErr(null);
                        create.mutate({ kind, note: note.trim() }, { onSuccess: () => { setKind(null); setNote(""); }, onError: (e2) => setErr(msg(e2)) });
                      }}
                    >
                      <label className="block text-sm text-ada-text-2">
                        What should change in your {kind === "training" ? "training program" : "nutrition plan"}?
                        <textarea
                          value={note}
                          onChange={(e) => setNote(e.target.value)}
                          maxLength={1000}
                          rows={3}
                          placeholder={kind === "training" ? "e.g. more chest volume, shoulder pain on overhead press" : "e.g. weight stalled for 2 weeks, hungry in the evening"}
                          className="ada-inset mt-1 w-full rounded-xl px-3 py-2 text-sm text-ada-text"
                        />
                      </label>
                      <div className="flex gap-2">
                        <Button type="submit" className="py-2 text-sm" loading={create.isPending} disabled={note.trim().length < 3}>Send to coach</Button>
                        <Button type="button" variant="subtle" className="py-2 text-sm" onClick={() => { setKind(null); setNote(""); }}>Cancel</Button>
                      </div>
                    </form>
                  ) : (
                    <div className="flex flex-wrap gap-2">
                      <Button variant="ghost" className="py-2 text-sm" onClick={() => setKind("training")}><Icon name="dumbbell" size={15} /> Update my training</Button>
                      <Button variant="ghost" className="py-2 text-sm" onClick={() => setKind("nutrition")}><Icon name="nutrition" size={15} /> Update my nutrition</Button>
                    </div>
                  )}
                </div>
              ) : null}

              {requests.data?.length ? (
                <ul className="space-y-2">
                  {requests.data.slice(0, 4).map((r) => (
                    <li key={r.id} className="ada-inset flex items-start justify-between gap-3 rounded-2xl px-4 py-3 text-sm">
                      <span className="min-w-0">
                        <span className="block font-medium text-ada-text">{r.kind === "training" ? "Training update" : "Nutrition update"}</span>
                        <span className="block truncate text-xs text-ada-muted">{r.note}</span>
                        {r.status === "rejected" && r.coach_note ? <span className="mt-1 block text-xs text-ada-text-2">Coach: {r.coach_note}</span> : null}
                        {r.status === "applied" ? (
                          <Link to={r.kind === "training" ? "/app/workout" : "/app/athlete"} className="mt-1 inline-block text-xs text-ada-teal hover:underline">
                            {r.kind === "training" ? "Open today's workout" : "See your dashboard"} →
                          </Link>
                        ) : null}
                      </span>
                      <span className="shrink-0 whitespace-nowrap"><Badge tone={STATUS_LABEL[r.status].tone}>{STATUS_LABEL[r.status].text}</Badge></span>
                    </li>
                  ))}
                </ul>
              ) : null}
            </>
          )}
        </div>
      ) : null}
    </section>
  );
}
