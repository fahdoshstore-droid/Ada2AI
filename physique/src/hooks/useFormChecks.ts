import { useQuery } from "@tanstack/react-query";
import { supabase } from "../lib/supabase";
import { useAuth } from "./useAuth";
import type { VideoAnalysis } from "../lib/types";

/** Finished form analyses of the coach's athletes. RLS limits rows to actively assigned athletes. */
export function useCoachFormChecks(limit = 50) {
  const { userId } = useAuth();
  return useQuery<VideoAnalysis[]>({
    queryKey: ["coach-form-checks", userId, limit],
    enabled: !!userId,
    queryFn: async () => {
      const { data, error } = await supabase
        .from("physique_video_analyses")
        .select("*, athlete:physique_athletes(display_name)")
        .in("status", ["done", "failed"])
        .order("created_at", { ascending: false })
        .limit(limit);
      if (error) throw error;
      return (data ?? []) as unknown as VideoAnalysis[];
    },
  });
}
