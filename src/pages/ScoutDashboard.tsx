/**
 * ScoutDashboard — Ada2AI (Elite Cinematic Redesign)
 * 
 * Changes:
 * 1. Eye button → navigate to /player/:id
 * 2. Share button → copy link to clipboard with toast
 * 3. Compare button → local comparison list (max 2 players)
 * 4. Download button → labeled "قريباً" until PDF feature is built
 * 5. Pagination → no more select('*') without limit
 * 6. React Query via useScoutPlayers (migrated hook)
 */
import { useState } from 'react'
import PageHeader from '../components/cinema/PageHeader';
import scoutStands from '../assets/cinema/scout-stands.jpg'
import { useNavigate } from 'react-router-dom'
import { motion } from 'framer-motion'
import { toast } from 'sonner'
import {
  UserSearch, Filter, Eye, Download, ClipboardCheck,
  Share2, GitCompareArrows, ChevronLeft, ChevronRight,
  AlertCircle
} from 'lucide-react'
import { useScoutPlayers } from '../hooks/useScoutPlayers'
import type { Player } from '../lib/supabase'
import EvaluationReport from '../components/evaluation/EvaluationReport'
import { trackEvent } from '../lib/analytics'
import { useEvaluations } from '../hooks/useEvaluations'
import { t, isEn } from '@/i18n'

// Filter values are stored/compared as Arabic; display goes through t(f) below.
const filters = ['الكل', 'مهاجم', 'وسط', 'مدافع', 'حارس', 'جناح'] // i18n-ignore i18n-keys: الكل | مهاجم | وسط | مدافع | حارس | جناح

export default function ScoutDashboard() {
  const navigate = useNavigate()
  const [activeFilter, setActiveFilter] = useState('الكل') // i18n-ignore: stored value
  const [page, setPage] = useState(0)
  const [compareList, setCompareList] = useState<string[]>([])
  const [reportFor, setReportFor] = useState<Player | null>(null)

  const [showAdvanced, setShowAdvanced] = useState(false)
  const [nameQuery, setNameQuery] = useState('')
  const [minAge, setMinAge] = useState('')
  const [maxAge, setMaxAge] = useState('')
  const [verifiedOnly, setVerifiedOnly] = useState(false)

  // Rating shown on each card = the coach's latest evaluation (newest first).
  // players.rating is a column default or hand-typed, so it is not shown.
  const { evaluations } = useEvaluations()
  const latestOverall = new Map<string, number>()
  for (const e of evaluations) {
    if (!latestOverall.has(e.player_id) && typeof e.overall === 'number') latestOverall.set(e.player_id, e.overall)
  }

  const { players: pagePlayers, loading, error, pageSize } = useScoutPlayers(
    activeFilter !== 'الكل' ? activeFilter : undefined, // i18n-ignore: stored value
    page
  )

  // Advanced filters refine the current page client-side (name/club, age range, verified).
  const q = nameQuery.trim().toLowerCase()
  const min = minAge ? Number(minAge) : null
  const max = maxAge ? Number(maxAge) : null
  const advancedActive = Boolean(q) || min !== null || max !== null || verifiedOnly
  const players = pagePlayers.filter((p) => {
    if (q && !`${p.name ?? ''} ${p.club ?? ''}`.toLowerCase().includes(q)) return false
    if (min !== null && (p.age == null || p.age < min)) return false
    if (max !== null && (p.age == null || p.age > max)) return false
    if (verifiedOnly && !p.is_verified) return false
    return true
  })

  // ── Actions ────────────────────────────────────────────────

  function handleView(playerId: string) {
    trackEvent('scoutViewedPlayer', { playerId })
    navigate(`/player/${playerId}`)
  }

  function handleShare(playerId: string) {
    const url = `${window.location.origin}/#/player/${playerId}`
    navigator.clipboard.writeText(url).then(() => {
      toast.success(t('تم نسخ رابط اللاعب'))
      trackEvent('scoutSharedPlayer', { playerId })
    }).catch(() => {
      toast.error(t('فشل نسخ الرابط'))
    })
  }

  function handleCompare(playerId: string) {
    setCompareList(prev => {
      if (prev.includes(playerId)) {
        return prev.filter(id => id !== playerId)
      }
      if (prev.length >= 2) {
        toast.info(t('يمكنك مقارنة لاعبين فقط في نفس الوقت'))
        return prev
      }
      trackEvent('scout_compare_added', { playerId })
      return [...prev, playerId]
    })
  }

  function handleFilterChange(f: string) {
    trackEvent('scout_filter_used', { filter: f })
    setActiveFilter(f)
    setPage(0) // reset to first page when filter changes
  }

  // ── Render ─────────────────────────────────────────────────

  return (
    <div className="min-h-screen bg-[#000A0F]">
      <PageHeader
        eyebrow={t('لوحة الكشافين')}
        image={scoutStands}
        imagePosition="20% 40%"
        icon={UserSearch}
        titleTop={t('اكتشف المواهب')}
        titleBottom={t('بذكاء اصطناعي متقدم')}
      />

      <div className="mx-auto max-w-7xl px-4 pt-6 sm:px-6 lg:px-8">
        <button
          onClick={() => navigate('/match-report')}
          className="flex w-full items-center justify-between gap-3 rounded-xl border border-teal-prime/25 bg-teal-prime/5 px-4 py-3 text-sm font-medium text-teal-prime transition-colors hover:border-teal-prime/50 hover:bg-teal-prime/10 arabic-text"
        >
          <span>{t('تقرير المباراة — اللاعبون وبطاقات الهوية الرياضية')}</span>
          <span aria-hidden="true">{isEn() ? '→' : '←'}</span>
        </button>
      </div>

      {/* Compare bar */}
      {compareList.length > 0 && (
        <div className="sticky top-0 z-10 glass-premium depth-lg border-b border-white/[0.06]">
          <div className="max-w-7xl mx-auto px-4 py-3 flex items-center justify-between">
            <span className="text-sm text-ice-muted arabic-text">
              {t('{length} / 2 لاعبين محددين للمقارنة', { length: compareList.length })}
            </span>
            {compareList.length === 2 && (
              <button
                onClick={() => navigate(`/compare?ids=${compareList.join(',')}`)}
                className="btn-primary text-sm arabic-text"
              >
                {t('مقارنة الآن')}
              </button>
            )}
          </div>
        </div>
      )}

      {/* Scout report — opens for one player at a time */}
      {reportFor && (
        <section className="relative scroll-mt-24 pt-8" id="scout-report">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <EvaluationReport
              key={reportFor.id}
              player={reportFor}
              variant="scout"
              onClose={() => setReportFor(null)}
            />
          </div>
        </section>
      )}

      {/* Filters & Players Grid */}
      <section className="relative py-16">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          {/* Filters */}
          <div className="flex flex-wrap gap-2 mb-8">
            {filters.map((f) => (
              <button
                key={f}
                onClick={() => handleFilterChange(f)}
                className={`px-4 py-2 rounded-xl text-sm font-medium transition-all duration-200 arabic-text ${
                  activeFilter === f
                    ? 'bg-gradient-to-r from-teal-prime to-scout-blue text-[#000A0F] shadow-lg shadow-teal-prime/20'
                    : 'glass-card text-ice-muted hover:text-ice-white hover:border-teal-prime/30'
                }`}
              >
                {t(f)}
              </button>
            ))}
            <button
              type="button"
              onClick={() => setShowAdvanced((v) => !v)}
              aria-expanded={showAdvanced}
              aria-controls="scout-advanced-filters"
              className={`flex items-center gap-2 px-4 py-2 rounded-xl glass-card transition-all mr-auto ${
                showAdvanced || advancedActive ? 'text-teal-prime border-teal-prime/40' : 'text-ice-muted hover:text-ice-white'
              }`}
            >
              <Filter className="w-4 h-4" />
              <span className="arabic-text">{t('تصفية متقدمة')}</span>
            </button>
          </div>

          {showAdvanced && (
            <div id="scout-advanced-filters" className="glass-card mb-8 grid gap-4 rounded-2xl p-5 sm:grid-cols-2 lg:grid-cols-4">
              <label className="flex flex-col gap-1.5 text-sm text-ice-muted arabic-text">
                {t('الاسم أو النادي')}
                <input
                  type="text"
                  value={nameQuery}
                  onChange={(e) => setNameQuery(e.target.value)}
                  placeholder={t('ابحث…')}
                  className="rounded-lg border border-white/10 bg-white/5 px-3 py-2 text-ice-white outline-none focus:border-teal-prime/50"
                />
              </label>
              <label className="flex flex-col gap-1.5 text-sm text-ice-muted arabic-text">
                {t('العمر من')}
                <input
                  type="number" min={5} max={60} inputMode="numeric"
                  value={minAge}
                  onChange={(e) => setMinAge(e.target.value)}
                  className="rounded-lg border border-white/10 bg-white/5 px-3 py-2 text-ice-white outline-none focus:border-teal-prime/50"
                />
              </label>
              <label className="flex flex-col gap-1.5 text-sm text-ice-muted arabic-text">
                {t('العمر إلى')}
                <input
                  type="number" min={5} max={60} inputMode="numeric"
                  value={maxAge}
                  onChange={(e) => setMaxAge(e.target.value)}
                  className="rounded-lg border border-white/10 bg-white/5 px-3 py-2 text-ice-white outline-none focus:border-teal-prime/50"
                />
              </label>
              <div className="flex flex-col justify-end gap-3">
                <label className="flex items-center gap-2 text-sm text-ice-muted arabic-text">
                  <input type="checkbox" checked={verifiedOnly} onChange={(e) => setVerifiedOnly(e.target.checked)} className="accent-teal-prime" />
                  {t('الموثقون فقط')}
                </label>
                <button
                  type="button"
                  onClick={() => { setNameQuery(''); setMinAge(''); setMaxAge(''); setVerifiedOnly(false) }}
                  className="self-start text-sm text-teal-prime hover:underline arabic-text"
                >
                  {t('مسح التصفية')}
                </button>
              </div>
              <p className="text-xs text-ice-muted/70 arabic-text sm:col-span-2 lg:col-span-4">
                {t('تُطبَّق على لاعبي الصفحة الحالية — {length} من {length2}', { length: players.length, length2: pagePlayers.length })}
              </p>
            </div>
          )}

          {/* Loading */}
          {loading && (
            <div className="flex items-center justify-center py-20">
              <div className="w-12 h-12 border-4 border-teal-prime border-t-transparent rounded-full animate-spin" />
            </div>
          )}

          {/* Error */}
          {!loading && error && (
            <div className="flex flex-col items-center justify-center py-20">
              <div className="glass-premium rounded-2xl p-8 text-center depth-md">
                <div className="w-16 h-16 rounded-2xl bg-red-500/10 flex items-center justify-center mx-auto mb-4">
                  <AlertCircle className="w-8 h-8 text-red-400" />
                </div>
                <p className="text-ice-muted text-lg arabic-text mb-4">{t('تعذّر تحميل بيانات اللاعبين')}</p>
                <button
                  onClick={() => window.location.reload()}
                  className="btn-ghost text-sm arabic-text"
                >
                  {t('إعادة المحاولة')}
                </button>
              </div>
            </div>
          )}

          {/* Empty */}
          {!loading && players.length === 0 && (
            <div className="flex flex-col items-center justify-center py-20">
              <div className="glass-premium rounded-2xl p-8 text-center depth-md">
                <div className="w-16 h-16 rounded-2xl bg-white/[0.03] flex items-center justify-center mx-auto mb-4">
                  <UserSearch className="w-8 h-8 text-ice-muted" />
                </div>
                <p className="text-ice-muted text-lg arabic-text">{t('لا يوجد لاعبون في هذه الفئة')}</p>
              </div>
            </div>
          )}

          {/* Grid */}
          {!loading && players.length > 0 && (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
              {players.map((player, i) => {
                const isInCompare = compareList.includes(player.id)
                return (
                  <motion.div
                    key={player.id}
                    initial={{ opacity: 0, y: 30 }}
                    whileInView={{ opacity: 1, y: 0 }}
                    viewport={{ once: true }}
                    transition={{ delay: i * 0.07, duration: 0.5 }}
                  >
                    <div className={`glass-premium rounded-2xl card-depth-hover border border-white/[0.06] p-6 group transition-all duration-300 ${
                      isInCompare ? '!border-teal-prime/40 !shadow-[0_0_24px_rgba(20,184,166,0.12)]' : ''
                    }`}>
                      <div className="flex items-start justify-between mb-4">
                        <div className="flex items-center gap-3">
                          <div className="w-14 h-14 rounded-xl bg-gradient-to-br from-teal-prime to-scout-blue flex items-center justify-center text-white font-bold text-lg shadow-lg shadow-teal-prime/20">
                            {(player.name || t('؟')).charAt(0)}
                          </div>
                          <div>
                            <h3 className="font-bold text-ice-white arabic-text font-display tracking-tight">
                              {(player.name || t('غير معروف')).split(' ')[0]}
                            </h3>
                            {player.position && (
                              <span className="inline-flex items-center px-2 py-0.5 rounded-md text-[11px] font-semibold bg-teal-prime/10 text-teal-prime border border-teal-prime/20 arabic-text">
                                {player.position ? t(player.position) : ''}
                              </span>
                            )}
                          </div>
                        </div>
                        {player.is_verified && (
                          <span className="status-badge status-badge--teal arabic-text">
                            {t('موثق')}
                          </span>
                        )}
                      </div>

                      <div className="grid grid-cols-3 gap-3 mb-4">
                        <div className="text-center bg-white/[0.03] rounded-xl p-3 border border-white/[0.04]">
                          <div className="text-lg font-bold text-ice-white">{player.age || '-'}</div>
                          <div className="text-[11px] text-ice-muted/60 arabic-text uppercase tracking-wider">{t('العمر')}</div>
                        </div>
                        <div className="text-center bg-white/[0.03] rounded-xl p-3 border border-white/[0.04]">
                          <div className="text-lg font-bold text-ice-white">{player.jersey_number || '-'}</div>
                          <div className="text-[11px] text-ice-muted/60 arabic-text uppercase tracking-wider">{t('القميص')}</div>
                        </div>
                        <div className="text-center bg-white/[0.03] rounded-xl p-3 border border-white/[0.04]">
                          <div className="text-lg font-bold font-display text-gradient-hero">{latestOverall.get(player.id) ?? '—'}</div>
                          <div className="text-[11px] text-ice-muted/60 arabic-text uppercase tracking-wider">{latestOverall.has(player.id) ? t('تقييم المدرب') : t('لم يُقيَّم')}</div>
                        </div>
                      </div>

                      {/* CTAs — all functional */}
                      <div className="flex gap-2 pt-4 border-t border-white/[0.06]">
                        {/* View — navigates to player profile */}
                        <button
                          onClick={() => handleView(player.id)}
                          className="flex-1 flex items-center justify-center gap-1.5 py-2.5 rounded-xl bg-gradient-to-r from-teal-prime/10 to-scout-blue/10 text-teal-prime text-xs font-semibold hover:from-teal-prime/20 hover:to-scout-blue/20 transition-all duration-200 arabic-text"
                        >
                          <Eye className="w-3.5 h-3.5" />
                          {t('عرض')}
                        </button>

                        {/* Evaluate — opens the scout report for this player */}
                        <button
                          onClick={() => {
                            setReportFor(player)
                            trackEvent('scout_report_opened', { playerId: player.id })
                            requestAnimationFrame(() =>
                              document.getElementById('scout-report')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
                            )
                          }}
                          title={t('تقييم')}
                          aria-label={t('تقييم {name}', { name: player.name || t('اللاعب') })}
                          className={`flex items-center justify-center w-10 h-10 rounded-xl transition-all duration-200 ${
                            reportFor?.id === player.id
                              ? 'bg-teal-prime text-navy-dark'
                              : 'bg-white/5 text-ice-muted hover:bg-white/10 hover:text-teal-prime'
                          }`}
                        >
                          <ClipboardCheck className="w-4 h-4" />
                        </button>

                        {/* Compare — toggles local selection */}
                        <button
                          onClick={() => handleCompare(player.id)}
                          title={t('مقارنة')}
                          className={`flex items-center justify-center w-10 h-10 rounded-xl transition-all duration-200 ${
                            isInCompare
                              ? 'bg-teal-prime/20 text-teal-prime shadow-md shadow-teal-prime/10'
                              : 'bg-white/[0.03] text-ice-muted hover:text-ice-white hover:bg-white/[0.06]'
                          }`}
                        >
                          <GitCompareArrows className="w-4 h-4" />
                        </button>

                        {/* Download — coming soon */}
                        <button
                          onClick={() => toast.info(t('تقارير PDF قريباً'))}
                          title={t('تنزيل التقرير')}
                          className="flex items-center justify-center w-10 h-10 rounded-xl bg-white/[0.03] text-ice-muted hover:text-ice-white hover:bg-white/[0.06] transition-all duration-200"
                        >
                          <Download className="w-4 h-4" />
                        </button>

                        {/* Share — copies link to clipboard */}
                        <button
                          onClick={() => handleShare(player.id)}
                          title={t('مشاركة')}
                          className="flex items-center justify-center w-10 h-10 rounded-xl bg-white/[0.03] text-ice-muted hover:text-ice-white hover:bg-white/[0.06] transition-all duration-200"
                        >
                          <Share2 className="w-4 h-4" />
                        </button>
                      </div>
                    </div>
                  </motion.div>
                )
              })}
            </div>
          )}

          {/* Pagination */}
          {!loading && (pagePlayers.length === pageSize || page > 0) && (
            <div className="flex items-center justify-center gap-3 mt-10">
              <button
                onClick={() => setPage(p => Math.max(0, p - 1))}
                disabled={page === 0}
                className="flex items-center gap-1.5 px-4 py-2.5 rounded-xl glass-premium text-ice-muted hover:text-ice-white disabled:opacity-30 disabled:cursor-not-allowed transition-all arabic-text text-sm"
              >
                <ChevronRight className="w-4 h-4" />
                {t('السابق')}
              </button>
              <span className="text-ice-muted text-sm font-medium arabic-text">{t('صفحة {n}', { n: page + 1 })}</span>
              <button
                onClick={() => setPage(p => p + 1)}
                disabled={pagePlayers.length < pageSize}
                className="flex items-center gap-1.5 px-4 py-2.5 rounded-xl glass-premium text-ice-muted hover:text-ice-white disabled:opacity-30 disabled:cursor-not-allowed transition-all arabic-text text-sm"
              >
                {t('التالي')}
                <ChevronLeft className="w-4 h-4" />
              </button>
            </div>
          )}
        </div>
      </section>

      {/* Stats */}
      <section className="relative py-16">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-6">
            {[
              { value: `${players.length}+`, label: t('لاعب في هذه الصفحة') },
              { value: `${new Set(players.map(p => p.club).filter(Boolean)).size}`, label: t('نادٍ مُمثَّل') },
              { value: `${new Set(players.map(p => p.position).filter(Boolean)).size}`, label: t('مركز مُغطَّى') },
              { value: `${players.filter(p => p.is_verified).length}`, label: t('لاعب موثق') },
            ].map((stat, i) => (
              <motion.div
                key={stat.label}
                initial={{ opacity: 0, y: 20 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                transition={{ delay: i * 0.1 }}
                className="glass-premium rounded-2xl p-6 text-center card-depth-hover"
              >
                <div className="text-2xl md:text-3xl font-bold font-display text-gradient-teal mb-1 tracking-tight">{stat.value}</div>
                <div className="text-sm text-ice-muted arabic-text">{stat.label}</div>
              </motion.div>
            ))}
          </div>
        </div>
      </section>
    </div>
  )
}