import { describe, it, expect, vi, beforeEach } from 'vitest';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

const state = vi.hoisted(() => ({
  actor: 'profile-athlete' as string | null,
  visible: [] as { id: string; profile_id: string; sport_id: string }[],
  error: null as Error | null,
  from: vi.fn(),
  in: vi.fn(),
}));
vi.mock('@/contexts/AuthContext', () => ({ useAuth: () => ({ user: state.actor ? { id: state.actor } : null }) }));
vi.mock('@/lib/supabase', () => ({ supabase: { schema: (schema: string) => { expect(schema).toBe('public'); return { from: state.from }; } } }));
import { getSportIdentities, sportIdForPlayer } from '@/services/sportIdentity';
import { mapPlayerToAthlete } from '@/lib/passport/supabase-mappers';
import SportIdentityBadge from '@/components/SportIdentityBadge';
import type { Player } from '@/lib/supabase';

const identity = { id: 'identity-record', profile_id: 'profile-athlete', sport_id: 'SID-FHD-001' };
const player = { id: 'distinct-player-uuid', user_id: identity.profile_id, profile_id: 'legacy-unrelated-id' } as Player;

beforeEach(() => {
  vi.clearAllMocks(); state.actor = identity.profile_id; state.visible = [identity]; state.error = null;
  state.in.mockImplementation(async () => ({ data: state.visible, error: state.error }));
  state.from.mockImplementation(table => {
    expect(table).toBe('sport_identities');
    return { select: vi.fn(() => ({ in: state.in })) };
  });
});

describe('canonical Sport ID / Passport mapping', () => {
  it('uses profiles.id via players.user_id and keeps the player UUID distinct', () => {
    const athlete = mapPlayerToAthlete(player, [], identity);
    expect(athlete.id).toBe(player.id);
    expect(athlete.sportId).toBe(identity.sport_id);
    expect(athlete.sportId).not.toBe(player.id);
  });
  it('does not invent Sport ID for a linked profile with no identity record', () => {
    expect(mapPlayerToAthlete(player).sportId).toBe('');
  });
  it('does not invent identity without user_id, even with a legacy profile_id', () => {
    expect(mapPlayerToAthlete({ ...player, user_id: null }, [], identity).sportId).toBe('');
    expect(mapPlayerToAthlete({ ...player, user_id: undefined }, [], identity).sportId).toBe('');
  });
  it('rejects another profile identity rather than matching names or player IDs', () => {
    expect(sportIdForPlayer(player, { ...identity, profile_id: player.id })).toBeNull();
    expect(sportIdForPlayer(player, { ...identity, profile_id: 'other-profile' })).toBeNull();
  });
  it('preserves existing non-identity football mapping', () => {
    const without = mapPlayerToAthlete(player);
    const withIdentity = mapPlayerToAthlete(player, [], identity);
    expect({ ...withIdentity, sportId: '' }).toEqual(without);
  });
});

describe('read-only identity lookup under existing RLS', () => {
  it('queries only explicitly linked profile IDs and deduplicates them', async () => {
    expect(await getSportIdentities([identity.profile_id, identity.profile_id])).toEqual({ [identity.profile_id]: identity });
    expect(state.in).toHaveBeenCalledWith('profile_id', [identity.profile_id]);
  });
  it('does not query for an unlinked player', async () => {
    expect(await getSportIdentities([])).toEqual({});
    expect(state.from).not.toHaveBeenCalled();
  });
  it('keeps RLS-hidden identities absent', async () => {
    state.visible = [];
    expect(await getSportIdentities([identity.profile_id])).toEqual({});
  });
  it('propagates denial/errors instead of substituting a UUID', async () => {
    state.error = new Error('permission denied');
    await expect(getSportIdentities([identity.profile_id])).rejects.toThrow('permission denied');
  });
  it('rejects an unexpected returned profile or duplicate identity', async () => {
    state.visible = [{ ...identity, profile_id: 'unrelated' }];
    await expect(getSportIdentities([identity.profile_id])).rejects.toThrow('Invalid or ambiguous');
    state.visible = [identity, identity];
    await expect(getSportIdentities([identity.profile_id])).rejects.toThrow('Invalid or ambiguous');
  });
});

async function badge(profileId: string | null) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  if (state.actor && profileId) await client.fetchQuery({
    queryKey: ['sport-identities', state.actor, [profileId]],
    queryFn: () => getSportIdentities([profileId]),
  });
  const html = renderToStaticMarkup(createElement(QueryClientProvider, { client }, createElement(SportIdentityBadge, { profileId })));
  client.clear();
  return html;
}

describe('athlete / coach Sport ID display (isolated RLS responses)', () => {
  it('shows the existing own identity without creating a football player', async () => {
    expect(await badge(identity.profile_id)).toContain('SID-FHD-001');
    expect(state.from).toHaveBeenCalledTimes(1);
  });
  it('shows an authorized coach the identity returned by the protected query', async () => {
    state.actor = 'authorized-coach';
    expect(await badge(identity.profile_id)).toContain('SID-FHD-001');
  });
  it('does not expose an identity hidden from an unauthorized coach', async () => {
    state.actor = 'unrelated-coach'; state.visible = [];
    expect(await badge(identity.profile_id)).toBe('');
  });
  it('does not read or display identities when signed out', async () => {
    state.actor = null;
    expect(await badge(identity.profile_id)).toBe('');
    expect(state.from).not.toHaveBeenCalled();
  });
  it('does not fall back to the signed-in coach for an unlinked player', async () => {
    state.actor = 'authorized-coach';
    expect(await badge(null)).toBe('');
    expect(state.from).not.toHaveBeenCalled();
  });
});
