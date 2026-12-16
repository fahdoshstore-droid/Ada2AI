import { useQuery } from '@tanstack/react-query';
import { useAuth } from '@/contexts/AuthContext';
import { getSportIdentities, type PlayerIdentityLink } from '@/services/sportIdentity';

export function useSportIdentities(profileIds: readonly string[]) {
  const { user } = useAuth();
  const ids = Array.from(new Set(profileIds.filter(Boolean))).sort();
  const query = useQuery({
    queryKey: ['sport-identities', user?.id, ids],
    enabled: !!user && ids.length > 0,
    queryFn: () => getSportIdentities(ids),
    staleTime: 0,
    gcTime: 0,
    retry: false,
  });
  // A hidden, missing or failed identity never falls back to a UUID or stale identity.
  return { ...query, identities: user && !query.isError ? query.data ?? {} : {} };
}

export function usePlayerSportIdentities(players: readonly PlayerIdentityLink[]) {
  return useSportIdentities(players.flatMap(player => player.user_id ? [player.user_id] : []));
}
