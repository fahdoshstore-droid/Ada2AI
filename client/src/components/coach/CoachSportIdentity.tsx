import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useAuth } from '@/contexts/AuthContext';
import { getAssignedSportPlayers } from '@/services/sportIdentity';
import SportIdentityBadge from '@/components/SportIdentityBadge';

/** Read-only real roster identity, separate from tactical/demo player markers. */
export default function CoachSportIdentity({ isRTL }: { isRTL: boolean }) {
  const { user } = useAuth();
  const [selection, setSelection] = useState<{ actor: string; player: string } | null>(null);
  const roster = useQuery({
    queryKey: ['coach-sport-roster', user?.id],
    queryFn: () => getAssignedSportPlayers(user!.id),
    enabled: !!user, staleTime: 0, gcTime: 0, retry: false,
  });
  if (!user) return null;
  const players = !roster.isError ? roster.data ?? [] : [];
  const selected = selection?.actor === user.id ? players.find(player => player.id === selection.player) : undefined;
  return <section className="rounded-2xl p-4" style={{ background: '#0D1220', border: '1px solid rgba(255,255,255,0.06)' }} data-testid="coach-sport-roster">
    <h3 className="font-bold text-white text-sm mb-3">{isRTL ? 'هوية اللاعب المرتبط' : 'Assigned player identity'}</h3>
    {roster.isPending ? <p className="text-xs text-gray-400" role="status">{isRTL ? 'جارٍ التحقق…' : 'Loading…'}</p> : roster.isError ?
      <p className="text-xs text-gray-400" role="status">{isRTL ? 'تعذر التحقق من اللاعبين المرتبطين.' : 'Assigned players could not be verified.'}</p> : !players.length ?
      <p className="text-xs text-gray-400">{isRTL ? 'لا يوجد لاعب كرة قدم مرتبط متاح لهذا الحساب.' : 'No assigned football player is available for this account.'}</p> :
      <select aria-label={isRTL ? 'اللاعب المرتبط' : 'Assigned player'} className="w-full rounded-lg bg-slate-900 text-white text-sm p-2" value={selected?.id ?? ''}
        onChange={event => setSelection({ actor: user.id, player: event.target.value })}>
        <option value="">{isRTL ? 'اختر لاعبًا' : 'Select a player'}</option>
        {players.map((player, index) => <option key={player.id} value={player.id}>{player.profile?.full_name || (isRTL ? `لاعب مرتبط ${index + 1}` : `Assigned player ${index + 1}`)}</option>)}
      </select>}
    {selected?.user_id ? <SportIdentityBadge key={user.id + selected.id} profileId={selected.user_id} /> : null}
  </section>;
}
