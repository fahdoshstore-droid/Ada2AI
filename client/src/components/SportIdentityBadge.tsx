import React from 'react';
import { useSportIdentities } from '@/hooks/useSportIdentity';

/** Call only in an existing profile/roster context; RLS decides identity visibility. */
export default function SportIdentityBadge({ profileId }: { profileId?: string | null }) {
  const { identities } = useSportIdentities(profileId ? [profileId] : []);
  const identity = profileId ? identities[profileId] : null;
  if (!identity) return null;
  return <p className="text-xs text-primary" dir="ltr" data-testid="sport-identity">Sport ID: {identity.sport_id}</p>;
}
