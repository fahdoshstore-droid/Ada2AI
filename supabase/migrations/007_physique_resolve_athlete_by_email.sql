-- Migration 007: Ada2Physique — Freeze Exception 001
-- Coach "Add Athlete by email" roster-assignment lookup.
--
-- Problem:
--   CoachDashboard.assignAthlete resolves an athlete's uid from their email before
--   inserting into physique_coach_athletes. The only user-facing SELECT policy on
--   public.profiles is "profiles_select_own" (auth.uid() = id OR service_role)
--   [migration 004:77], and RLS is enabled on profiles [002:102]. A coach therefore
--   cannot read another user's profile row → the email lookup always returns NULL
--   → "Athlete not found" for every real athlete.
--
-- Fix (additive + narrow):
--   A SECURITY DEFINER lookup that returns ONLY the athlete's uuid, and ONLY when
--   (a) the caller is a coach AND (b) the matched profile has user_type = 'athlete'.
--   This mirrors the existing physique_is_admin() / physique_is_assigned_coach()
--   SECURITY DEFINER helper pattern (migration 006, SECTION B).
--
--   This deliberately does NOT widen the profiles SELECT RLS policy: a row-level
--   policy would expose every column of every athlete row to any coach and enable
--   enumeration. This function returns a single uuid (or NULL) — no arbitrary
--   profile data, no enumeration, no coach/admin rows, no column exposure.
--
-- Safety:
--   * CREATE OR REPLACE — idempotent; no tables, policies, or columns dropped.
--   * SECURITY DEFINER + SET search_path = public — bypasses RLS without recursion
--     (identical pattern to physique_is_admin).
--   * auth.uid() is session-derived and valid under SECURITY DEFINER.
--   * Existing profiles SELECT RLS (profiles_select_own) is untouched; all other
--     RLS protections are preserved.
--   * Execute revoked from PUBLIC/anon; granted to authenticated only.

CREATE OR REPLACE FUNCTION public.physique_resolve_athlete_by_email(p_email text)
RETURNS uuid
LANGUAGE sql
SECURITY DEFINER
STABLE
SET search_path = public
AS $$
  SELECT p.id
  FROM public.profiles p
  WHERE p.email = p_email
    AND p.user_type = 'athlete'
    AND EXISTS (
      SELECT 1 FROM public.profiles c
      WHERE c.id = auth.uid()
        AND c.user_type = 'coach'
    )
  LIMIT 1;
$$;

-- Lock down execution: only authenticated users may call (the function itself
-- further gates on the caller being a coach, returning NULL otherwise).
REVOKE EXECUTE ON FUNCTION public.physique_resolve_athlete_by_email(text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.physique_resolve_athlete_by_email(text) TO authenticated;

-- ════════════════════════════════════════════════════════════════════
-- VERIFICATION CHECKLIST
--   [x] Additive only: one new function; no tables / policies / columns dropped.
--   [x] Returns only a uuid (no arbitrary profile columns exposed).
--   [x] Non-coach callers (athlete / anon) get NULL — cannot enumerate profiles.
--   [x] Only user_type = 'athlete' rows are resolvable (coach/admin emails → NULL).
--   [x] Existing profiles SELECT RLS (profiles_select_own) unchanged.
--   [x] Mirrors physique_is_admin() SECURITY DEFINER + search_path pattern.
-- ════════════════════════════════════════════════════════════════════
