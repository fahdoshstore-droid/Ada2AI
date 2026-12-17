/**
 * VideoAnalysis — Ada2AI
 *
 * Real player-facing analysis page.
 * Reads analyses from usePlayerAnalyses(user.id).
 * No fake data — all values come from Supabase.
 */
import { useNavigate } from 'react-router-dom'
import { motion } from 'framer-motion'
import {
  Film, Clock, Loader2, CheckCircle2, XCircle,
  Upload, AlertCircle
} from 'lucide-react'
import { useAuth } from '../contexts/AuthContext'
import { usePlayerAnalyses } from '../hooks/useAnalysis'
import { toUiStatus } from '../services/analysis'
import { AnalysisResultsView } from '../components/coach/AnalysisResultsView'
import PageHeader from '../components/cinema/PageHeader'
import matchAerial from '../assets/cinema/match-aerial.jpg'
import { t, dir, formatDate } from '@/i18n'

const STATUS_CONFIG: Record<string, { icon: typeof Clock; label: string; color: string; spin?: boolean }> = {
  queued: { icon: Clock, label: t('في الانتظار'), color: 'text-amber-400 bg-amber-400/10' },
  processing: { icon: Loader2, label: t('جارٍ التحليل'), color: 'text-blue-400 bg-blue-400/10', spin: true },
  completed: { icon: CheckCircle2, label: t('مكتمل'), color: 'text-teal-prime bg-teal-prime/10' },
  failed: { icon: XCircle, label: t('فشل'), color: 'text-red-400 bg-red-400/10' },
}

/** `status` must already be an English UI key — convert the Arabic DB value with toUiStatus() first. */
function StatusBadge({ status }: { status: string }) {
  const cfg = STATUS_CONFIG[status] ?? STATUS_CONFIG.queued
  const Icon = cfg.icon
  return (
    <span className={`inline-flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-lg arabic-text ${cfg.color}`}>
      <Icon className={`w-3.5 h-3.5${cfg.spin ? ' animate-spin' : ''}`} />
      {cfg.label}
    </span>
  )
}

export default function VideoAnalysis() {
  const { user, profile } = useAuth()
  const navigate = useNavigate()
  // Players upload from their own page; coaches upload from the workspace.
  const uploadPath = profile?.user_type === 'player' ? '/player/upload' : '/coach/workspace?tab=player-analysis'
  const { analyses, loading, error } = usePlayerAnalyses(user?.id ?? '')

  if (!user) {
    return (
      <div dir={dir()} className="min-h-screen bg-navy flex items-center justify-center">
        <p className="text-ice-muted arabic-text">{t('يرجى تسجيل الدخول أولاً')}</p>
      </div>
    )
  }

  if (error) {
    return (
      <div dir={dir()} className="min-h-screen bg-navy flex items-center justify-center px-4">
        <div className="glass-card rounded-2xl p-8 max-w-md w-full text-center">
          <AlertCircle className="w-12 h-12 text-red-400 mx-auto mb-4" />
          <p className="text-red-400 arabic-text mb-4">{error}</p>
          <button
            onClick={() => window.location.reload()}
            className="px-5 py-2 rounded-xl bg-teal-prime/10 text-teal-prime text-sm arabic-text hover:bg-teal-prime/20"
          >
            {t('إعادة المحاولة')}
          </button>
        </div>
      </div>
    )
  }

  return (
    <div dir={dir()} className="min-h-screen bg-[#000A0F]">
      <PageHeader
        eyebrow={t('تحليل الفيديو')}
        image={matchAerial}
        imagePosition="30% 50%"
        icon={Film}
        titleTop={t('تحليلات')}
        titleBottom={t('الفيديو')}
        reverseLinesInEnglish
        description={t('كل فيديو رفعته، وحالة تحليله، ونتائجه حين تكتمل.')}
      >
        <button
          onClick={() => navigate(uploadPath)}
          className="mt-6 inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-teal-prime to-scout-blue px-5 py-2.5 text-sm font-bold text-navy-dark transition-all hover:shadow-lg hover:shadow-teal-prime/25 arabic-text"
        >
          <Upload className="w-4 h-4" />
          {t('رفع فيديو')}
        </button>
      </PageHeader>
      <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 pb-16">

        {/* Loading */}
        {loading && (
          <div className="flex items-center justify-center py-20">
            <Loader2 className="w-10 h-10 text-teal-prime animate-spin" />
          </div>
        )}

        {/* Empty state */}
        {!loading && analyses.length === 0 && (
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            className="glass-card rounded-2xl p-10 text-center max-w-md mx-auto"
          >
            <div className="w-16 h-16 rounded-2xl bg-teal-prime/10 flex items-center justify-center mx-auto mb-6">
              <Film className="w-8 h-8 text-teal-prime" />
            </div>
            <h2 className="text-xl font-black text-ice-white arabic-text mb-2">{t('لا توجد تحليلات بعد')}</h2>
            <p className="text-ice-muted arabic-text mb-6">
              {t('ارفع فيديو أولاً ليتم تحليله بواسطة الذكاء الاصطناعي')}
            </p>
            <button
              onClick={() => navigate(uploadPath)}
              className="flex items-center gap-2 mx-auto px-6 py-3 rounded-xl btn-primary text-sm arabic-text hover:shadow-lg hover:shadow-teal-prime/25 transition-all"
            >
              <Upload className="w-4 h-4" />
              {t('ارفع فيديو')}
            </button>
          </motion.div>
        )}

        {/* Analyses list */}
        {!loading && analyses.length > 0 && (
          <div className="space-y-4">
            {analyses.map(analysis => {
              // DB stores Arabic ('قيد المعالجة' | 'مكتمل' | 'فشل'); normalise to the English
              // keys used by STATUS_CONFIG and by the comparisons below.
              const uiStatus = toUiStatus(analysis.status)
              return (
              <motion.div
                key={analysis.id}
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                className="glass-card rounded-2xl p-5"
              >
                {/* Header: title + status */}
                <div className="flex items-center justify-between mb-4">
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 rounded-xl bg-white/5 flex items-center justify-center">
                      <Film className="w-5 h-5 text-teal-prime" />
                    </div>
                    <div>
                      <h3 className="text-ice-white font-medium arabic-text">
                        {analysis.title || t('تحليل فيديو')}
                      </h3>
                      <p className="text-ice-muted text-xs arabic-text">
                        {analysis.created_at
                          ? formatDate(analysis.created_at, {
                              year: 'numeric', month: 'short', day: 'numeric'
                            })
                          : t('تاريخ غير معروف')}
                      </p>
                    </div>
                  </div>
                  <StatusBadge status={uiStatus} />
                </div>

                {/* Results for completed analyses */}
                {uiStatus === 'completed' && analysis.analysis_data && (
                  <div className="mt-3 pt-3 border-t border-white/5">
                    <AnalysisResultsView results={analysis.analysis_data} />
                  </div>
                )}

                {/* Error for failed */}
                {uiStatus === 'failed' && analysis.analysis_data?.error && (
                  <div className="mt-3 pt-3 border-t border-white/5">
                    <div className="bg-red-400/10 rounded-lg p-3 border border-red-400/20">
                      <p className="text-sm text-red-400 arabic-text">⚠️ {analysis.analysis_data.error}</p>
                    </div>
                  </div>
                )}

                {/* Video link */}
                {analysis.video_url && (
                  <div className="mt-3 pt-3 border-t border-white/5">
                    <a
                      href={analysis.video_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-2 text-sm text-teal-prime hover:text-teal-prime/80 transition-colors arabic-text"
                    >
                      <Film className="w-4 h-4" />
                      {t('مشاهدة الفيديو')}
                    </a>
                  </div>
                )}
              </motion.div>
              )
            })}
          </div>
        )}
      </div>
    </div>
  )
}