-- ====================================================================
-- 008: Exercise media and detail fields (additive, no breaking changes)
-- Adds: image_url, common_mistakes, coach_note to physique_exercise_library
-- ====================================================================

-- Additive columns to exercise library
ALTER TABLE public.physique_exercise_library
  ADD COLUMN IF NOT EXISTS image_url text,
  ADD COLUMN IF NOT EXISTS common_mistakes text,
  ADD COLUMN IF NOT EXISTS coach_note text;

-- Exercise media storage bucket (public read, admin write)
-- Exercise media is NOT private athlete data
INSERT INTO storage.buckets (id, name, public)
  VALUES ('exercise-media', 'exercise-media', true)
  ON CONFLICT (id) DO NOTHING;

-- RLS: public read for exercise media
DROP POLICY IF EXISTS "exercise_media_select_public" ON storage.objects;
CREATE POLICY "exercise_media_select_public" ON storage.objects
  FOR SELECT USING (bucket_id = 'exercise-media');

-- RLS: admin/coach write for exercise media
DROP POLICY IF EXISTS "exercise_media_write_admin" ON storage.objects;
CREATE POLICY "exercise_media_write_admin" ON storage.objects
  FOR INSERT WITH CHECK (
    bucket_id = 'exercise-media'
    AND (public.physique_is_admin() OR public.physique_is_coach())
  );

DROP POLICY IF EXISTS "exercise_media_update_admin" ON storage.objects;
CREATE POLICY "exercise_media_update_admin" ON storage.objects
  FOR UPDATE USING (
    bucket_id = 'exercise-media'
    AND (public.physique_is_admin() OR public.physique_is_coach())
  );

DROP POLICY IF EXISTS "exercise_media_delete_admin" ON storage.objects;
CREATE POLICY "exercise_media_delete_admin" ON storage.objects
  FOR DELETE USING (
    bucket_id = 'exercise-media'
    AND (public.physique_is_admin() OR public.physique_is_coach())
  );
