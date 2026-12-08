import { useState } from "react";
import { Link, Navigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { supabase } from "../../lib/supabase";
import { useAuth } from "../../hooks/useAuth";
import { useCoachProfile } from "../../hooks/useProfile";
import {
  useCoachPendingRequests,
  useAcceptRequest,
  useRejectRequest,
} from "../../hooks/useRequests";
import {
  Button,
  Card,
  EmptyState,
  IconBadge,
  LoadingState,
  PageHeader,
  SectionTitle,
  StatNumber,
} from "../../components/ui";
import { Icon } from "../../components/Icon";
import { HeroBanner } from "../../components/Media";
import type { CheckInStatus, CoachAthlete } from "../../lib/types";
import { t } from "../../i18n";
import { enumLabel } from "../../i18n/labels";

interface RosterRow extends CoachAthlete {
  athlete: {
    display_name: string | null;
    goal: string | null;
    competition_category: string | null;
    experience_level: string | null;
  } | null;
}

interface CheckInLite {
  id: string;
  athlete_id: string;
  check_in_date: string;
  status: CheckInStatus;
  bodyweight_kg: number | null;
  athlete: { display_name: string | null } | null;
}

/** Coach-facing athlete check-in status (maps to the spec's traffic-light). */
type AthleteCheckInStatus = "reviewed" | "submitted" | "overdue";

const STATUS_META: Record<
  AthleteCheckInStatus,
  { label: string; dot: string; text: string }
> = {
  reviewed: { label: "Reviewed", dot: "bg-ada-success", text: "text-ada-success bg-ada-success/10" },
  submitted: { label: "Submitted", dot: "bg-ada-amber", text: "text-ada-amber bg-ada-amber/10" },
  overdue: { label: "Overdue", dot: "bg-ada-red", text: "text-ada-red bg-ada-red/10" },
};

/** Sort rank: pending (submitted) first → overdue → reviewed last. */
const STATUS_RANK: Record<AthleteCheckInStatus, number> = {
  submitted: 0,
  overdue: 1,
  reviewed: 2,
};

const OVERDUE_DAYS = 7;
const MS_PER_DAY = 86_400_000;

/**
 * Derive an athlete's traffic-light status from their latest check-in.
 *  - submitted  → pending coach review (yellow)
 *  - reviewed   → up to date if within the weekly window (green), else overdue (red)
 *  - none/draft → no submitted check-in this week (red)
 */
function athleteStatus(latest: CheckInLite | undefined): AthleteCheckInStatus {
  if (!latest) return "overdue";
  if (latest.status === "submitted") return "submitted";
  if (latest.status === "reviewed") {
    const ageMs =
      Date.now() - new Date(`${latest.check_in_date}T00:00:00`).getTime();
    return ageMs > OVERDUE_DAYS * MS_PER_DAY ? "overdue" : "reviewed";
  }
  return "overdue";
}

function StatusPill({ status }: { status: AthleteCheckInStatus }) {
  const meta = STATUS_META[status];
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-medium ${meta.text}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${meta.dot}`} />
      {t(meta.label)}
    </span>
  );
}

export function CoachDashboard() {
  const { userId } = useAuth();
  const { data: profile, isLoading } = useCoachProfile();

  const pendingRequests = useCoachPendingRequests();
  const acceptRequest = useAcceptRequest();
  const rejectRequest = useRejectRequest();
  const [rejectingId, setRejectingId] = useState<string | null>(null);
  const [rejectReason, setRejectReason] = useState("");

  const roster = useQuery<RosterRow[]>({
    queryKey: ["coach-roster", userId],
    enabled: !!userId,
    queryFn: async () => {
      const { data, error } = await supabase
        .from("physique_coach_athletes")
        .select(
          "*, athlete:physique_athletes(display_name, goal, competition_category, experience_level)",
        )
        .eq("coach_id", userId!)
        .eq("status", "active")
        .order("started_at", { ascending: false });
      if (error) throw error;
      return (data ?? []) as unknown as RosterRow[];
    },
  });

  const programs = useQuery<number>({
    queryKey: ["coach-programs-count", userId],
    enabled: !!userId,
    queryFn: async () => {
      const { count, error } = await supabase
        .from("physique_programs")
        .select("*", { count: "exact", head: true })
        .eq("created_by", userId!);
      if (error) throw error;
      return count ?? 0;
    },
  });

  // RLS auto-filters to check-ins of athletes assigned to this coach.
  const checkins = useQuery<CheckInLite[]>({
    queryKey: ["coach-dashboard-checkins", userId],
    enabled: !!userId,
    queryFn: async () => {
      const { data, error } = await supabase
        .from("physique_check_ins")
        .select(
          "id, athlete_id, check_in_date, status, bodyweight_kg, athlete:physique_athletes(display_name)",
        )
        .order("check_in_date", { ascending: false })
        .limit(100);
      if (error) throw error;
      return (data ?? []) as unknown as CheckInLite[];
    },
  });

  // Latest check-in per athlete (data is already ordered by date desc).
  const latestByAthlete = new Map<string, CheckInLite>();
  for (const ci of checkins.data ?? []) {
    if (!latestByAthlete.has(ci.athlete_id)) latestByAthlete.set(ci.athlete_id, ci);
  }
  const latestOverall = checkins.data?.[0] ?? null;
  const checkinsLoading = checkins.isLoading;
  const pendingCount = checkinsLoading
    ? null
    : [...latestByAthlete.values()].filter((c) => c.status === "submitted")
        .length;

  if (isLoading) return <LoadingState />;
  if (!profile) return <Navigate to="/onboard" replace />;

  const sortedRoster = [...(roster.data ?? [])].sort(
    (a, b) =>
      STATUS_RANK[athleteStatus(latestByAthlete.get(a.athlete_id))] -
      STATUS_RANK[athleteStatus(latestByAthlete.get(b.athlete_id))],
  );

  const kpis: { label: string; value: number | null; sub: string; tone?: "alert" | "teal" }[] = [
    { label: t("Athletes"), value: roster.data?.length ?? null, sub: t("on your roster"), tone: "teal" },
    { label: t("Programs"), value: typeof programs.data === "number" ? programs.data : null, sub: t("created") },
    {
      label: t("Pending check-ins"),
      value: pendingCount,
      sub: pendingCount ? t("awaiting review") : t("all caught up"),
      tone: pendingCount ? "alert" : undefined,
    },
  ];

  return (
    <div className="ada-stagger space-y-8 sm:space-y-10">
      <HeroBanner photo="coach-portrait" alt={t("Ada2Physique coach portrait in the gym")} position="50% 8%">
        <PageHeader
          eyebrow={t("Command center")}
          title={profile.display_name ? t("Coach {name}", { name: profile.display_name }) : t("Coach dashboard")}
          subtitle={
            <>
              {profile.specialties.length ? profile.specialties.join(" · ") : t("Set your specialties")} ·{" "}
              {t("{n} yrs experience", { n: profile.years_experience ?? "—" })}
            </>
          }
          action={
            <>
              <Link to="/app/checkins">
                <Button className="py-3">
                  <Icon name="checkin" size={16} /> {t("Review check-ins")}
                  {pendingCount ? (
                    <span className="rounded-full bg-ada-navy/15 px-2 py-0.5 font-mono-num text-xs">{pendingCount}</span>
                  ) : null}
                </Button>
              </Link>
              <Link to="/app/programs">
                <Button variant="ghost" className="py-3">
                  <Icon name="plus" size={15} /> {t("Generate program")}
                </Button>
              </Link>
            </>
          }
        />
      </HeroBanner>

      {/* ── Coaching requests ── */}
      <section className="ada-glass rounded-[var(--radius-panel)] p-6 sm:p-7">
        <SectionTitle
          hint={
            pendingRequests.data?.length
              ? String(pendingRequests.data.length)
              : undefined
          }
        >
          {t("Coaching requests")}
        </SectionTitle>
        {pendingRequests.isLoading ? (
          <LoadingState label={t("Loading requests…")} />
        ) : pendingRequests.data?.length ? (
          <ul className="mt-4 space-y-3">
            {pendingRequests.data.map((req) => (
              <li key={req.id} className="ada-inset rounded-2xl p-4 sm:p-5">
                <div className="flex items-start gap-3">
                  <span className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-gradient-to-br from-ada-teal-soft to-ada-ocean font-mono-num text-xs font-semibold text-ada-navy">
                    {(req.athleteName ?? t("Athlete")).slice(0, 2)}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="font-semibold text-ada-text">
                      {req.athleteName ?? t("New athlete")}
                    </div>
                    <div className="text-xs text-ada-muted">{t("New coaching request")}</div>
                    {req.message ? (
                      <p className="mt-2 rounded-xl bg-white/[0.03] px-3 py-2 text-sm text-ada-text-2" dir="auto">
                        {req.message}
                      </p>
                    ) : null}
                  </div>
                </div>

                {rejectingId === req.id ? (
                  <div className="mt-4 rounded-xl bg-ada-navy/40 p-3">
                    <div className="text-sm font-medium text-ada-text">
                      {t("Decline this coaching request?")}
                    </div>
                    <input
                      className="ada-input mt-2"
                      value={rejectReason}
                      onChange={(e) => setRejectReason(e.target.value)}
                      placeholder={t("Reason (optional)")}
                    />
                    <div className="mt-3 flex flex-wrap gap-2">
                      <Button
                        variant="danger"
                        className="py-2"
                        loading={rejectRequest.isPending}
                        onClick={async () => {
                          try {
                            await rejectRequest.mutateAsync({
                              requestId: req.id,
                              reason: rejectReason,
                            });
                          } catch {
                            /* spec §27 — no raw errors surfaced */
                          }
                          setRejectingId(null);
                          setRejectReason("");
                        }}
                      >
                        {t("Decline request")}
                      </Button>
                      <Button
                        variant="ghost"
                        className="py-2"
                        onClick={() => {
                          setRejectingId(null);
                          setRejectReason("");
                        }}
                      >
                        {t("Cancel")}
                      </Button>
                    </div>
                  </div>
                ) : (
                  <div className="mt-4 flex flex-wrap gap-2">
                    <Button
                      className="py-2"
                      loading={acceptRequest.isPending}
                      onClick={() => acceptRequest.mutate(req.id)}
                    >
                      {t("Accept request")}
                    </Button>
                    <Button
                      variant="ghost"
                      className="py-2"
                      onClick={() => {
                        setRejectingId(req.id);
                        setRejectReason("");
                      }}
                    >
                      {t("Decline")}
                    </Button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState
            title={t("No new requests")}
            description={t("Coaching requests from athletes will appear here.")}
            icon={<Icon name="users" size={20} />}
          />
        )}
      </section>

      {/* ── KPI strip: one surface, not many cards ── */}
      <section className="ada-glass overflow-hidden rounded-[var(--radius-panel)]">
        <div className="grid grid-cols-2 divide-white/[0.06] sm:grid-cols-4 sm:divide-x rtl:sm:divide-x-reverse">
          {kpis.map((k) => (
            <div key={k.label} className="relative px-5 py-6 sm:px-7 sm:py-8">
              {k.tone === "alert" ? (
                <span aria-hidden className="absolute end-5 top-6 h-2 w-2 rounded-full bg-ada-red shadow-[0_0_12px_#FF5A52]" />
              ) : null}
              <div className="text-[0.8125rem] text-ada-text-2">{k.label}</div>
              <div className="mt-4">
                {k.value == null ? (
                  <span className="font-mono-num text-[2.75rem] leading-none text-ada-faint">—</span>
                ) : (
                  <StatNumber value={k.value} size="lg" />
                )}
              </div>
              <div className={`mt-2 text-xs ${k.tone === "alert" ? "text-ada-red" : "text-ada-muted"}`}>{k.sub}</div>
            </div>
          ))}
          <div className="relative px-5 py-6 sm:px-7 sm:py-8">
            <div className="text-[0.8125rem] text-ada-text-2">{t("Status")}</div>
            <div className="mt-4 flex flex-col gap-2 text-sm">
              <span className={`inline-flex items-center gap-2 ${profile.is_verified ? "text-ada-success" : "text-ada-muted"}`}>
                <Icon name={profile.is_verified ? "check" : "minus"} size={15} /> {profile.is_verified ? t("Verified") : t("Not verified")}
              </span>
              <span className={`inline-flex items-center gap-2 ${profile.is_accepting_athletes ? "text-ada-teal" : "text-ada-muted"}`}>
                <Icon name={profile.is_accepting_athletes ? "users" : "minus"} size={15} />
                {profile.is_accepting_athletes ? t("Accepting athletes") : t("Roster closed")}
              </span>
            </div>
          </div>
        </div>
      </section>

      <div className="grid gap-6 xl:grid-cols-[1fr_360px] xl:gap-8">
        {/* ── Roster with check-in status ── */}
        <Card className="sm:p-7">
          <SectionTitle hint={t("Pending first")}>{t("Your athletes")}</SectionTitle>
          {roster.isLoading ? (
            <LoadingState label={t("Loading roster…")} />
          ) : sortedRoster.length ? (
            <ul className="space-y-2">
              {sortedRoster.map((row) => {
                const status = athleteStatus(latestByAthlete.get(row.athlete_id));
                const name = row.athlete?.display_name ?? t("Unnamed athlete");
                return (
                  <li key={row.id}>
                    <Link
                      to={`/app/checkins?athlete=${row.athlete_id}`}
                      className="ada-inset group flex items-center justify-between gap-3 rounded-2xl px-4 py-3.5 transition-all duration-300 hover:-translate-y-0.5 hover:bg-white/[0.05]"
                    >
                      <div className="flex min-w-0 items-center gap-3">
                        <span className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-gradient-to-br from-ada-teal-soft to-ada-ocean font-mono-num text-xs font-semibold text-ada-navy">
                          {name.slice(0, 2).toUpperCase()}
                        </span>
                        <div className="min-w-0">
                          <div className="truncate font-semibold text-ada-text">{name}</div>
                          <div className="truncate text-xs text-ada-muted">
                            {enumLabel(row.athlete?.competition_category ?? "none")} ·{" "}
                            {row.athlete?.experience_level ? enumLabel(row.athlete.experience_level) : "—"} ·{" "}
                            {row.athlete?.goal ? enumLabel(row.athlete.goal) : "—"}
                          </div>
                        </div>
                      </div>
                      <div className="flex shrink-0 items-center gap-3">
                        {checkinsLoading ? <span className="text-xs text-ada-muted">…</span> : <StatusPill status={status} />}
                        <Icon name="chevron" size={16} className="text-ada-muted transition-transform group-hover:translate-x-0.5 rtl:group-hover:-translate-x-0.5" />
                      </div>
                    </Link>
                  </li>
                );
              })}
            </ul>
          ) : (
            <EmptyState
              title={t("No athletes yet")}
              description={t("Athletes will appear here as soon as you accept their coaching requests.")}
              icon={<Icon name="users" size={20} />}
              action={
                <Link to="/coaches">
                  <Button variant="ghost">{t("View your public profile")}</Button>
                </Link>
              }
            />
          )}
        </Card>

        <div className="space-y-6">
          {/* ── Latest check-in ── */}
          <Card>
            <SectionTitle hint={t("Latest")}>{t("Latest check-in")}</SectionTitle>
            {checkinsLoading ? (
              <LoadingState label={t("Loading latest check-in…")} />
            ) : latestOverall ? (
              <Link
                to={`/app/checkins?athlete=${latestOverall.athlete_id}`}
                className="ada-inset group block rounded-2xl p-4 transition hover:bg-white/[0.05]"
              >
                <div className="flex items-center justify-between gap-3">
                  <div className="flex min-w-0 items-center gap-3">
                    <IconBadge name="checkin" />
                    <div className="min-w-0">
                      <div className="truncate font-semibold text-ada-text">
                        {latestOverall.athlete?.display_name ?? t("Athlete")}
                      </div>
                      <div className="font-mono-num text-xs text-ada-muted">
                        {latestOverall.check_in_date}
                        {latestOverall.bodyweight_kg != null ? ` · ${t("{n} kg", { n: latestOverall.bodyweight_kg })}` : ""}
                      </div>
                    </div>
                  </div>
                  <StatusPill status={athleteStatus(latestOverall)} />
                </div>
                <div className="mt-3 inline-flex items-center gap-1 text-xs text-ada-teal">
                  {t("Open")} <Icon name="arrow" size={13} />
                </div>
              </Link>
            ) : (
              <EmptyState
                title={t("No check-ins yet")}
                description={t("Athletes will appear here once they submit a weekly check-in.")}
                icon={<Icon name="checkin" size={20} />}
              />
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}
