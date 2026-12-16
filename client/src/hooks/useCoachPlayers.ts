/**
 * useCoachPlayers - Fetch players assigned to a coach via football_coach_players
 * Joins players with profiles for full roster data
 */
import { useQuery } from '@tanstack/react-query'
import { supabase, type Player, type Profile } from '@/lib/supabase'

export interface CoachPlayer extends Player {
  profile?: Profile
  coach_player_status?: string
}

export function useCoachPlayers(coachId: string | null) {
  const {
    data: players,
    error,
    isLoading,
    isError,
  } = useQuery<CoachPlayer[]>({
    queryKey: ['coachPlayers', coachId],
    queryFn: async () => {
      if (!coachId) return []

      const { data: coach, error: coachErr } = await supabase.schema('public')
        .from('coaches')
        .select('id')
        .eq('user_id', coachId)
        .maybeSingle()
      if (coachErr) throw coachErr
      if (!coach) return []

      const { data: linkData, error: linkErr } = await supabase.schema('public')
        .from('football_coach_players')
        .select('player_id, status')
        .eq('coach_id', coach.id)
        .eq('status', 'active')
      if (linkErr) throw linkErr
      if (!linkData?.length) return []

      const playerIds = linkData.map(l => l.player_id)
      const statusMap = Object.fromEntries(linkData.map(l => [l.player_id, l.status]))

      const { data, error: pErr } = await supabase.schema('public')
        .from('players')
        .select('*, profile:profiles(*)')
        .in('id', playerIds)

      if (pErr) throw pErr

      return (data || []).map((p: Player) => ({
        ...p,
        coach_player_status: statusMap[p.id] || 'active',
      })) as CoachPlayer[]
    },
    enabled: !!coachId,
    staleTime: 2 * 60 * 1000,
  })

  return { players: players ?? [], error, isLoading, isError }
}
