import { useQuery } from "@tanstack/react-query";
import { api, ApiError } from "../../lib/api";
import { Card, ErrorState, LoadingState, SectionTitle, Stat } from "../../components/ui";
import type { AdminStatsResponse } from "../../lib/types";
import { t } from "../../i18n";

export function AdminDashboard() {
  const stats = useQuery<AdminStatsResponse, ApiError>({
    queryKey: ["admin-stats"],
    queryFn: () => api.get<AdminStatsResponse>("/admin/stats"),
    retry: 0,
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">{t("Platform analytics")}</h1>
        <p className="mt-1 text-sm text-ada-muted">
          {t("Live aggregates from the Ada2Physique backend (service-role).")}
        </p>
      </div>

      {stats.isLoading ? (
        <LoadingState label={t("Loading platform stats…")} />
      ) : stats.error ? (
        <Card>
          <SectionTitle>{t("Admin stats")}</SectionTitle>
          <ErrorState
            message={`${t("Could not load admin stats (HTTP {status}).", { status: stats.error.status })} ${
              stats.error.status === 401
                ? t("Re-authenticate as an admin.")
                : stats.error.status === 403
                  ? t("Admin access required.")
                  : t("Ensure the backend is deployed and reachable.")
            }`}
          />
        </Card>
      ) : stats.data ? (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
            <Stat label={t("Athletes")} value={stats.data.athletes} accent />
            <Stat label={t("Coaches")} value={stats.data.coaches} />
            <Stat label={t("Active assignments")} value={stats.data.active_assignments} />
            <Stat label={t("Programs")} value={stats.data.programs} />
            <Stat label={t("Nutrition plans")} value={stats.data.nutrition_plans} />
            <Stat label={t("Check-ins (30d)")} value={stats.data.check_ins_30d} />
            <Stat label={t("AI reports (30d)")} value={stats.data.ai_reports_30d} accent />
          </div>
          <Card>
            <p className="text-sm text-ada-muted">
              {t("All figures are computed server-side by the trusted Ada2Physique enforcer and reflect real rows across the")}{" "}
              <code className="text-ada-teal">physique_*</code>{" "}{/* i18n-ignore: table prefix */}
              {t("namespace. No mock data.")}
            </p>
          </Card>
        </>
      ) : null}
    </div>
  );
}
