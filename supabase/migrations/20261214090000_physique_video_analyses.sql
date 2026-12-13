-- Ada2Physique — video form analyses (Phase 2, MVP: Romanian deadlift).
--
-- NOT APPLIED AUTOMATICALLY. Review, then apply with the Supabase CLI / SQL editor.
-- Additive only: one new table + RLS. Touches no existing table.
--
-- Rows are written exclusively by the backend (service role) after it has
-- verified ownership of the uploaded video. Clients can only READ:
--   * the athlete  → own rows
--   * their assigned coach → via physique_is_assigned_coach()
--   * admins       → all rows
-- Media lives in the existing private `physique-videos` bucket under
--   <athlete_uid>/analysis/<analysis_id>/annotated.mp4 | report.png
-- so the existing owner-only storage policy and /uploads/signed-url apply unchanged.

CREATE TABLE IF NOT EXISTS public.physique_video_analyses (
  id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  athlete_id           uuid NOT NULL REFERENCES public.physique_athletes(athlete_id) ON DELETE CASCADE,
  workout_log_id       uuid REFERENCES public.physique_workout_logs(id) ON DELETE SET NULL,
  movement             text NOT NULL CHECK (movement IN ('romanian_deadlift')),
  load_kg              numeric CHECK (load_kg IS NULL OR (load_kg >= 0 AND load_kg <= 1000)),
  video_path           text NOT NULL,
  annotated_video_path text,
  report_image_path    text,
  status               text NOT NULL DEFAULT 'queued'
                         CHECK (status IN ('queued', 'processing', 'done', 'failed')),
  report               jsonb,
  error                text,
  analyzer_version     text,
  duration_ms          integer,
  created_at           timestamptz NOT NULL DEFAULT now(),
  started_at           timestamptz,
  completed_at         timestamptz,
  updated_at           timestamptz NOT NULL DEFAULT now(),
  -- the stored video must live in the athlete's own folder
  CONSTRAINT physique_video_analyses_own_folder CHECK (video_path LIKE athlete_id::text || '/%')
);

CREATE INDEX IF NOT EXISTS idx_physique_video_analyses_athlete
  ON public.physique_video_analyses (athlete_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_physique_video_analyses_open
  ON public.physique_video_analyses (status) WHERE status IN ('queued', 'processing');

DROP TRIGGER IF EXISTS trg_physique_video_analyses_updated_at ON public.physique_video_analyses;
CREATE TRIGGER trg_physique_video_analyses_updated_at BEFORE UPDATE ON public.physique_video_analyses
  FOR EACH ROW EXECUTE FUNCTION public.update_updated_at();

ALTER TABLE public.physique_video_analyses ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "physique_video_analyses_select" ON public.physique_video_analyses;
CREATE POLICY "physique_video_analyses_select" ON public.physique_video_analyses
  FOR SELECT TO authenticated
  USING (
    athlete_id = (SELECT auth.uid())
    OR public.physique_is_assigned_coach(athlete_id)
    OR public.physique_is_admin()
  );

-- Athletes may remove their own analyses (storage objects are removed by the app).
DROP POLICY IF EXISTS "physique_video_analyses_delete_own" ON public.physique_video_analyses;
CREATE POLICY "physique_video_analyses_delete_own" ON public.physique_video_analyses
  FOR DELETE TO authenticated
  USING (athlete_id = (SELECT auth.uid()));

-- No INSERT / UPDATE policies on purpose: results are written by the backend only,
-- so a client cannot forge or edit an analysis.
