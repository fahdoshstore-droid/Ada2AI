-- Ada2Physique — plan update requests (training / nutrition) for subscribed athletes.
--
-- NOT APPLIED AUTOMATICALLY. Review, then apply with the Supabase CLI / SQL editor.
-- Additive only: two new tables + RLS. Touches no existing table.
--
-- Flow: athlete (active subscription) asks for a training or nutrition update
--   -> coach generates an AI DRAFT (stored in a coach-only table)
--   -> coach approves (backend applies it to programs / nutrition) or rejects.
-- All writes are done by the backend (service role) after authorisation checks;
-- clients can only READ. The unapproved AI draft lives in its own table so the
-- athlete can never read it before the coach approves.

CREATE TABLE IF NOT EXISTS public.physique_plan_update_requests (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  athlete_id      uuid NOT NULL REFERENCES public.physique_athletes(athlete_id) ON DELETE CASCADE,
  coach_id        uuid NOT NULL REFERENCES public.physique_coaches(coach_id) ON DELETE CASCADE,
  subscription_id uuid REFERENCES public.physique_subscriptions(id) ON DELETE SET NULL,
  kind            text NOT NULL CHECK (kind IN ('training', 'nutrition')),
  note            text NOT NULL CHECK (char_length(note) BETWEEN 3 AND 1000),
  status          text NOT NULL DEFAULT 'requested'
                    CHECK (status IN ('requested', 'draft_ready', 'applied', 'rejected')),
  coach_note      text CHECK (coach_note IS NULL OR char_length(coach_note) <= 1000),
  applied_ref     uuid,            -- program id or nutrition plan id created on approval
  created_at      timestamptz NOT NULL DEFAULT now(),
  decided_at      timestamptz,
  updated_at      timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_physique_plan_update_requests_athlete
  ON public.physique_plan_update_requests (athlete_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_physique_plan_update_requests_coach
  ON public.physique_plan_update_requests (coach_id, status, created_at DESC);

DROP TRIGGER IF EXISTS trg_physique_plan_update_requests_updated_at ON public.physique_plan_update_requests;
CREATE TRIGGER trg_physique_plan_update_requests_updated_at BEFORE UPDATE ON public.physique_plan_update_requests
  FOR EACH ROW EXECUTE FUNCTION public.update_updated_at();

ALTER TABLE public.physique_plan_update_requests ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "physique_plan_update_requests_select" ON public.physique_plan_update_requests;
CREATE POLICY "physique_plan_update_requests_select" ON public.physique_plan_update_requests
  FOR SELECT TO authenticated
  USING (
    athlete_id = (SELECT auth.uid())
    OR coach_id = (SELECT auth.uid())
    OR public.physique_is_admin()
  );

-- Coach-only AI drafts (never readable by the athlete).
CREATE TABLE IF NOT EXISTS public.physique_plan_update_drafts (
  request_id  uuid PRIMARY KEY REFERENCES public.physique_plan_update_requests(id) ON DELETE CASCADE,
  draft       jsonb NOT NULL,
  model       text,
  created_at  timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE public.physique_plan_update_drafts ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "physique_plan_update_drafts_select_coach" ON public.physique_plan_update_drafts;
CREATE POLICY "physique_plan_update_drafts_select_coach" ON public.physique_plan_update_drafts
  FOR SELECT TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.physique_plan_update_requests r
      WHERE r.id = request_id AND r.coach_id = (SELECT auth.uid())
    )
    OR public.physique_is_admin()
  );
