import { useQuery } from '@tanstack/react-query';
import { useAuth } from '../hooks/useAuth';
import { getPhysiqueSportIdentity } from '../lib/sportIdentity';

/** Invoked only for an athlete already shown by the existing authorized roster. */
export function SportIdentityBadge({ profileId }: { profileId: string }) {
  const { userId } = useAuth();
  const identity = useQuery({
    queryKey: ['physique-sport-identity', userId, profileId],
    enabled: !!userId && !!profileId,
    queryFn: () => getPhysiqueSportIdentity(profileId),
    staleTime: 0,
    gcTime: 0,
  });
  if (!userId || !identity.data || identity.isError) return null;
  return <p className="text-xs text-ada-teal" dir="ltr">Sport ID: {identity.data.identity.sport_id}</p>;
}
