/**
 * TrackIdentityLinker — «ربط المسارات باللاعبين»
 *
 * The hinge of the whole analysis pipeline. Every metric the vision service
 * produces is attached to a temporary track_id; the engine labels it
 * "track_id is NOT player_id". This screen is where a coach says which track
 * is which player, writing the link the rest of the product reads.
 *
 * Deliberately unglamorous: tracks ordered by how long they were actually
 * visible, each showing the evidence behind it, and nothing auto-matched.
 * A guess here would silently attach one player's running to another.
 */
import { useMemo, useState } from 'react'
import { Link2, Link2Off, Loader2, UserCheck } from 'lucide-react'
import type { Player } from '../../lib/supabase'
import { useMatchTracks, useLinkTrack } from '../../hooks/useTrackLinks'
import { t, dir } from '@/i18n'

interface Props {
  matchId: string
  /** The coach's own roster — the only players a track may be linked to. */
  players: Player[]
}

const TEAM_COLOR: Record<number, string> = { 1: '#00DCC8', 2: '#0095E0' }

export default function TrackIdentityLinker({ matchId, players }: Props) {
  const { tracks, links, loading, error } = useMatchTracks(matchId)
  const { link, unlink } = useLinkTrack(matchId)
  const [choice, setChoice] = useState<Record<string, string>>({})

  const linkByTrack = useMemo(() => {
    const m = new Map<string, (typeof links)[number]>()
    for (const l of links) m.set(`${l.analysis_id}:${l.track_id}`, l)
    return m
  }, [links])

  const playerById = useMemo(() => new Map(players.map(p => [p.id, p])), [players])

  // 61 players across 11 clubs sit in one list otherwise. Grouping by club
  // is what makes the coach's own squad findable in a flat <select>.
  const byClub = useMemo(() => {
    const groups = new Map<string, Player[]>()
    for (const player of players) {
      const club = player.club || t('بدون نادٍ')
      const bucket = groups.get(club)
      if (bucket) bucket.push(player)
      else groups.set(club, [player])
    }
    return Array.from(groups.entries()).sort((a, b) => a[0].localeCompare(b[0], 'ar'))
  }, [players])
  const linkedCount = tracks.filter(trk => linkByTrack.get(`${trk.analysisId}:${trk.trackId}`)?.player_id).length

  if (loading) {
    return (
      <p className="glass-card flex items-center gap-2 rounded-2xl p-6 text-sm text-ice-muted arabic-text" role="status">
        <Loader2 className="h-4 w-4 animate-spin" /> {t('جارٍ تحميل لاعبي المباراة…')}
      </p>
    )
  }

  if (error) {
    return (
      <p className="glass-card rounded-2xl p-6 text-sm text-gold arabic-text" role="status">
        {t('تعذّر تحميل اللاعبين. حاول مرة أخرى.')}
      </p>
    )
  }

  if (!tracks.length) {
    return (
      <p className="glass-card rounded-2xl p-6 text-sm text-ice-muted arabic-text">
        {t('لم يُرصد لاعبون في هذه المباراة بعد. ارفع فيديو المباراة وحلّله أولاً.')}
      </p>
    )
  }

  return (
    <div className="glass-card rounded-2xl p-5 md:p-6" dir={dir()}>
      <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h3 className="text-lg font-black tracking-tightest text-ice-white arabic-text">{t('من هو كل لاعب؟')}</h3>
          <p className="mt-1 max-w-xl text-sm text-ice-muted arabic-text">
            {t('كل رقم هنا لاعب ظهر في الفيديو، والرقم مؤقت وليس رقم القميص. اختر اسم اللاعب لكل رقم ليدخل في بطاقته.')}
          </p>
        </div>
        <span className="rounded-full border border-teal-prime/30 px-3 py-1 text-xs font-bold text-teal-prime">
          <span className="num">{linkedCount}</span> / <span className="num">{tracks.length}</span> {t('محدَّد')}
        </span>
      </div>

      {!players.length && (
        <p className="mb-4 rounded-xl border border-gold/30 bg-gold/5 p-3 text-sm text-gold arabic-text">
          {t('لا يوجد لاعبون في قائمتك. أضف لاعبيك أولاً لتحدد أسماءهم هنا.')}
        </p>
      )}

      <ul className="flex flex-col divide-y divide-white/[0.06]">
        {tracks.map(trk => {
          const key = `${trk.analysisId}:${trk.trackId}`
          const existing = linkByTrack.get(key)
          const linkedPlayer = existing?.player_id ? playerById.get(existing.player_id) : undefined
          const isLinked = !!existing?.player_id
          const busy = link.isPending || unlink.isPending

          return (
            <li key={key} className="flex flex-wrap items-center gap-3 py-3">
              <span
                className="flex h-9 w-14 flex-none items-center justify-center rounded-lg border text-xs font-bold"
                style={{
                  color: trk.team ? TEAM_COLOR[trk.team] : '#8A97A6',
                  borderColor: trk.team ? `${TEAM_COLOR[trk.team]}55` : 'rgba(238,239,238,.15)',
                }}
                title={trk.team ? t('الفريق {team}', { team: trk.team }) : t('فريق غير محدد')}
              >
                <span className="num">#{trk.trackId}</span>
              </span>

              <span className="flex-1 min-w-[140px] text-xs text-ice-muted arabic-text">
                {t('مرات الظهور:')} <span className="num text-ice-white">{trk.framesVisible ?? 0}</span>
                <span className="mx-2 opacity-40">·</span>
                {/* totalDistanceMeters comes from the backend's fixed 100 px/m
                    (graph.py), not from the pitch — it is not a distance, so it
                    is not shown until the match is calibrated. */}
                <span className="text-ice-muted/70">{t('المسافة تظهر بعد ضبط الملعب')}</span>
              </span>

              {isLinked ? (
                <>
                  <span className="flex items-center gap-1.5 text-sm font-bold text-teal-prime arabic-text">
                    <UserCheck className="h-4 w-4" />
                    {linkedPlayer?.name ?? t('لاعب مرتبط')}
                  </span>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => existing && unlink.mutate(existing.id)}
                    className="flex items-center gap-1.5 rounded-lg border border-white/15 px-3 py-2 text-xs font-bold text-ice-muted transition-colors hover:border-gold/40 hover:text-gold disabled:opacity-50 arabic-text"
                  >
                    <Link2Off className="h-3.5 w-3.5" /> {t('إلغاء')}
                  </button>
                </>
              ) : (
                <>
                  <label className="sr-only" htmlFor={`sel-${key}`}>{t('اختر اسم اللاعب رقم {id}', { id: trk.trackId })}</label>
                  <select
                    id={`sel-${key}`}
                    value={choice[key] ?? ''}
                    disabled={!players.length || busy}
                    onChange={e => setChoice(c => ({ ...c, [key]: e.target.value }))}
                    className="min-w-[150px] rounded-lg border border-white/10 bg-[#05080f] px-3 py-2 text-sm text-ice-white outline-none focus:border-teal-prime/50 disabled:opacity-50 arabic-text"
                  >
                    <option value="">{t('— اختر لاعباً —')}</option>
                    {byClub.map(([club, group]) => (
                      <optgroup key={club} label={club}>
                        {group.map(p => (
                          <option key={p.id} value={p.id}>{p.name || t('بدون اسم')}{p.position ? ` · ${t(p.position)}` : ''}</option>
                        ))}
                      </optgroup>
                    ))}
                  </select>
                  <button
                    type="button"
                    disabled={!choice[key] || busy}
                    onClick={() => {
                      const p = playerById.get(choice[key])
                      if (!p) return
                      link.mutate({
                        analysisId: trk.analysisId,
                        trackId: trk.trackId,
                        playerId: p.id,
                        playerProfileId: p.user_id ?? null,
                        existingLinkId: existing?.id ?? null,
                      })
                    }}
                    className="flex items-center gap-1.5 rounded-lg bg-teal-prime px-4 py-2 text-xs font-bold text-navy-dark transition-opacity disabled:opacity-40 arabic-text"
                  >
                    {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Link2 className="h-3.5 w-3.5" />}
                    {t('حفظ')}
                  </button>
                </>
              )}
            </li>
          )
        })}
      </ul>

      {(link.error || unlink.error) && (
        <p className="mt-4 text-sm text-gold arabic-text">
          {t('تعذّر الحفظ: {error}', { error: (link.error ?? unlink.error)?.message })}
        </p>
      )}
    </div>
  )
}
