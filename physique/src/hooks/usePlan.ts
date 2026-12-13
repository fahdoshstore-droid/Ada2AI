import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { supabase } from "../lib/supabase";
import { useAuth } from "./useAuth";
import type {
  CoachOffer,
  NutritionDraft,
  PlanUpdateKind,
  PlanUpdateRequest,
  SubscriptionView,
  TrainingDraft,
} from "../lib/types";

/* ───────── athlete ───────── */

/** The athlete's active coach (null when none). */
export function useMyActiveCoach() {
  const { userId } = useAuth();
  return useQuery<{ coach_id: string; name: string | null } | null>({
    queryKey: ["my-active-coach", userId],
    enabled: !!userId,
    queryFn: async () => {
      const { data, error } = await supabase
        .from("physique_coach_athletes")
        .select("coach_id, coach:physique_coaches(display_name)")
        .eq("athlete_id", userId!)
        .eq("status", "active")
        .maybeSingle();
      if (error) throw error;
      if (!data) return null;
      const row = data as unknown as { coach_id: string; coach: { display_name: string | null } | null };
      return { coach_id: row.coach_id, name: row.coach?.display_name ?? null };
    },
  });
}

export function useCoachOffers(coachId: string | undefined) {
  return useQuery<CoachOffer[]>({
    queryKey: ["coach-offers", coachId],
    enabled: !!coachId,
    queryFn: async () => {
      const { data, error } = await supabase
        .from("physique_coach_offers")
        .select("*")
        .eq("coach_id", coachId!)
        .eq("is_active", true)
        .order("sort_order", { ascending: true });
      if (error) throw error;
      return (data ?? []) as CoachOffer[];
    },
  });
}

export function useMySubscription(coachId: string | undefined) {
  const { userId } = useAuth();
  return useQuery<SubscriptionView | null>({
    queryKey: ["my-subscription", userId, coachId],
    enabled: !!userId && !!coachId,
    queryFn: async () => {
      const { data, error } = await supabase
        .from("physique_subscriptions")
        .select("*, offer:physique_coach_offers(name, price_amount, currency, billing_interval)")
        .eq("athlete_id", userId!)
        .eq("coach_id", coachId!)
        .maybeSingle();
      if (error) throw error;
      return (data as unknown as SubscriptionView | null) ?? null;
    },
  });
}

export function useSubscribe() {
  const qc = useQueryClient();
  return useMutation<SubscriptionView, Error, string>({
    mutationFn: (offerId) => api.post<SubscriptionView>("/subscriptions", { offer_id: offerId }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["my-subscription"] }),
  });
}

export function useCancelPendingSubscription() {
  const qc = useQueryClient();
  return useMutation<void, Error, string>({
    mutationFn: async (id) => {
      const { error } = await supabase.from("physique_subscriptions").update({ status: "cancelled" }).eq("id", id);
      if (error) throw error;
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["my-subscription"] }),
  });
}

export function useMyPlanRequests() {
  const { userId } = useAuth();
  return useQuery<PlanUpdateRequest[]>({
    queryKey: ["my-plan-requests", userId],
    enabled: !!userId,
    queryFn: async () => {
      const { data, error } = await supabase
        .from("physique_plan_update_requests")
        .select("*")
        .eq("athlete_id", userId!)
        .order("created_at", { ascending: false })
        .limit(10);
      if (error) throw error;
      return (data ?? []) as PlanUpdateRequest[];
    },
  });
}

export function useCreatePlanRequest() {
  const qc = useQueryClient();
  return useMutation<PlanUpdateRequest, Error, { kind: PlanUpdateKind; note: string }>({
    mutationFn: (body) => api.post<PlanUpdateRequest>("/plan-updates", body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["my-plan-requests"] }),
  });
}

/* ───────── coach ───────── */

export function usePendingSubscriptions() {
  const { userId } = useAuth();
  return useQuery<SubscriptionView[]>({
    queryKey: ["coach-pending-subs", userId],
    enabled: !!userId,
    queryFn: async () => {
      const { data, error } = await supabase
        .from("physique_subscriptions")
        .select("*, athlete:physique_athletes(display_name), offer:physique_coach_offers(name, price_amount, currency, billing_interval)")
        .eq("coach_id", userId!)
        .eq("status", "pending")
        .order("created_at", { ascending: false });
      if (error) throw error;
      return (data ?? []) as unknown as SubscriptionView[];
    },
  });
}

export function useConfirmSubscription() {
  const qc = useQueryClient();
  return useMutation<unknown, Error, string>({
    mutationFn: (id) => api.post(`/subscriptions/${id}/confirm`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["coach-pending-subs"] });
      qc.invalidateQueries({ queryKey: ["coach-roster"] });
    },
  });
}

export function useCoachPlanRequests() {
  const { userId } = useAuth();
  return useQuery<PlanUpdateRequest[]>({
    queryKey: ["coach-plan-requests", userId],
    enabled: !!userId,
    queryFn: async () => {
      const { data, error } = await supabase
        .from("physique_plan_update_requests")
        .select("*, athlete:physique_athletes(display_name)")
        .eq("coach_id", userId!)
        .order("created_at", { ascending: false })
        .limit(50);
      if (error) throw error;
      return (data ?? []) as unknown as PlanUpdateRequest[];
    },
  });
}

export function usePlanDraft(requestId: string | null, enabled: boolean) {
  return useQuery<{ draft: TrainingDraft | NutritionDraft } | null>({
    queryKey: ["plan-draft", requestId],
    enabled: !!requestId && enabled,
    queryFn: async () => {
      const { data, error } = await supabase
        .from("physique_plan_update_drafts")
        .select("draft")
        .eq("request_id", requestId!)
        .maybeSingle();
      if (error) throw error;
      return (data as { draft: TrainingDraft | NutritionDraft } | null) ?? null;
    },
  });
}

export function useMakeDraft() {
  const qc = useQueryClient();
  return useMutation<unknown, Error, string>({
    mutationFn: (id) => api.post(`/plan-updates/${id}/draft`),
    onSuccess: (_d, id) => {
      qc.invalidateQueries({ queryKey: ["plan-draft", id] });
      qc.invalidateQueries({ queryKey: ["coach-plan-requests"] });
    },
  });
}

export function useDecidePlanRequest() {
  const qc = useQueryClient();
  return useMutation<unknown, Error, { id: string; approve: boolean; coach_note?: string }>({
    mutationFn: ({ id, approve, coach_note }) => api.post(`/plan-updates/${id}/decision`, { approve, coach_note: coach_note || null }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["coach-plan-requests"] });
      qc.invalidateQueries({ queryKey: ["plan-draft"] });
    },
  });
}
