import { supabase } from '@/lib/supabase';

export interface SportIdentity {
  id: string;
  profile_id: string;
  sport_id: string;
}
export interface PlayerIdentityLink { id: string; user_id?: string | null }

/** Never derives a business identity from a player UUID or a display name. */
export function sportIdForPlayer(player: PlayerIdentityLink, identity?: SportIdentity | null): string | null {
  return player.user_id && identity?.profile_id === player.user_id && identity.sport_id
    ? identity.sport_id : null;
}

/** Read existing identities through the caller's Supabase session and RLS only. */
export async function getSportIdentities(profileIds: readonly string[]): Promise<Record<string, SportIdentity>> {
  const ids = Array.from(new Set(profileIds.filter(Boolean)));
  if (!ids.length) return {};
  const { data, error } = await supabase.schema('public').from('sport_identities')
    .select('id,profile_id,sport_id').in('profile_id', ids);
  if (error) throw error;
  const identities: Record<string, SportIdentity> = {};
  for (const identity of (data || []) as SportIdentity[]) {
    if (!ids.includes(identity.profile_id) || !identity.id || !identity.sport_id || identities[identity.profile_id]) {
      throw new Error('Invalid or ambiguous Sport Identity response');
    }
    identities[identity.profile_id] = identity;
  }
  return identities;
}

export interface AssignedSportPlayer extends PlayerIdentityLink {
  profile: { id: string; full_name: string | null } | null;
}

/** Football coach assignment relation, under the caller's session/RLS.
 * Never falls back to a public player list or to Physique assignments.
 */
export async function getAssignedSportPlayers(coachId: string): Promise<AssignedSportPlayer[]> {
  // RLS resolves the authenticated coach through coaches.user_id.  Do not
  // substitute a profile role, public roster, club text, or Physique relation.
  if (!coachId) return [];
  const { data: links, error: linkError } = await supabase.schema('public').from('football_coach_players')
    .select('coach_id,player_id,status').eq('status', 'active');
  if (linkError) throw linkError;
  if ((links || []).some(link => link.status !== 'active')) {
    throw new Error('Coach assignment mismatch');
  }
  const ids = Array.from(new Set((links || []).map(link => String(link.player_id))));
  if (!ids.length) return [];
  const { data, error } = await supabase.schema('public').from('players')
    .select('id,user_id,profile:profiles(id,full_name)').in('id', ids);
  if (error) throw error;
  const players = (data || []) as unknown as AssignedSportPlayer[];
  if (players.some(player => !ids.includes(player.id) || (player.profile && player.profile.id !== player.user_id))) {
    throw new Error('Assigned player/profile mismatch');
  }
  return players;
}
