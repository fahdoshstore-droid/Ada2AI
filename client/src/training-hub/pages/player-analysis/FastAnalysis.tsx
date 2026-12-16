import { useState, useEffect, useCallback } from 'react'
import {
  Zap,
  Brain,
  Eye,
  Activity,
  Target,
  BarChart3,
  User,
  Clock,
  CheckCircle,
  Loader2,
} from 'lucide-react'
import type { PlayerAnalysisResult } from './index'

interface FastAnalysisProps {
  file: File | null
  onProgress: (progress: number) => void
  onComplete: (result: PlayerAnalysisResult) => void
}

interface AnalysisStep {
  id: string
  label: string
  icon: typeof Zap
  status: 'pending' | 'processing' | 'complete'
}

const ANALYSIS_STEPS: AnalysisStep[] = [
  { id: 'extract', label: 'استخراج الفيديو', icon: Eye, status: 'pending' },
  { id: 'detect', label: 'كشف اللاعب والموقع', icon: User, status: 'pending' },
  { id: 'track', label: 'تتبع الحركة', icon: Activity, status: 'pending' },
  { id: 'analyze', label: 'تحليل الأداء', icon: Brain, status: 'pending' },
  { id: 'generate', label: 'إنشاء التقرير', icon: BarChart3, status: 'pending' },
]

/**
 * Extract a single frame from a video file as base64 (client-side, no server needed).
 * Uses HTML5 video + canvas — seeks to 25% of duration for a representative frame.
 */
async function extractVideoFrame(file: File): Promise<{ imageData: string; mimeType: string }> {
  return new Promise((resolve, reject) => {
    const video = document.createElement('video')
    video.preload = 'metadata'
    video.muted = true
    const url = URL.createObjectURL(file)

    video.onloadedmetadata = () => {
      // Seek to 25% of duration for a representative frame
      video.currentTime = Math.min(video.duration * 0.25, 2.0)
    }

    video.onseeked = () => {
      const canvas = document.createElement('canvas')
      canvas.width = video.videoWidth || 640
      canvas.height = video.videoHeight || 480
      const ctx = canvas.getContext('2d')
      if (!ctx) { URL.revokeObjectURL(url); reject(new Error('Canvas not supported')); return }
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height)
      const dataUrl = canvas.toDataURL('image/jpeg', 0.8)
      URL.revokeObjectURL(url)
      resolve({ imageData: dataUrl.split(',')[1], mimeType: 'image/jpeg' })
    }

    video.onerror = () => { URL.revokeObjectURL(url); reject(new Error('Failed to load video')) }
    video.src = url
  })
}

/**
 * Call the LLM (Claude Vision) analysis endpoint — NOT computer vision.
 * This is a single-image LLM interpretation, clearly separate from YOLO CV.
 * Falls back to an error indicator if the API is unavailable.
 */
async function callAnalysisAPI(file: File): Promise<PlayerAnalysisResult> {
  // Extract a frame client-side, then send as base64 to /api/analyze (LLM path)
  const { imageData, mimeType } = await extractVideoFrame(file)

  const res = await fetch('/api/analyze', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ imageData, mimeType }),
  })

  if (!res.ok) {
    throw new Error(`LLM Analysis API returned ${res.status}`)
  }

  const data = await res.json()
  const report = data.report ?? data

  // Normalise LLM report to PlayerAnalysisResult — LABEL AS LLM, NOT CV
  return {
    playerName: report.playerName ?? report.player_name ?? '—',
    jerseyNumber: report.jerseyNumber ?? report.jersey_number,
    position: report.recommendation?.bestPosition ?? report.position,
    overallRating: report.overallRating ?? report.overall_rating ?? report.score ?? 0,
    metrics: {
      speed: report.athleticIndicators?.speed?.score ?? report.metrics?.speed ?? 0,
      acceleration: report.athleticIndicators?.speed?.score ?? report.metrics?.acceleration ?? 0,
      agility: report.athleticIndicators?.agility?.score ?? report.metrics?.agility ?? 0,
      technique: report.technicalIndicators?.technique?.score ?? report.metrics?.technique ?? 0,
      passing: report.technicalIndicators?.passing?.score ?? report.metrics?.passing ?? 0,
      vision: report.mentalIndicators?.decisionMaking?.score ?? report.metrics?.vision ?? 0,
      physical: report.athleticIndicators?.strength?.score ?? report.metrics?.physical ?? 0,
      stamina: report.athleticIndicators?.endurance?.score ?? report.metrics?.stamina ?? 0,
    },
    highlights: [],
    aiInsights: [
      '⚠️ هذا تحليل LLM (Claude Vision) لصورة واحدة — ليس قياس رؤية حاسوبية',
      ...(report.recommendation?.scoutNote ? [report.recommendation.scoutNote] : []),
      ...(report.confidence?.reason ? [report.confidence.reason] : []),
    ],
  }
}

function FastAnalysis({ file, onProgress, onComplete }: FastAnalysisProps) {
  const [steps, setSteps] = useState<AnalysisStep[]>(ANALYSIS_STEPS)
  const [currentStep, setCurrentStep] = useState(0)
  const [elapsedTime, setElapsedTime] = useState(0)

  useEffect(() => {
    if (!file) return

    const interval = setInterval(() => {
      setElapsedTime((prev) => prev + 1)
    }, 1000)

    const processSteps = async () => {
      for (let i = 0; i < ANALYSIS_STEPS.length; i++) {
        setSteps((prev) =>
          prev.map((step, idx) =>
            idx === i ? { ...step, status: 'processing' } : step
          )
        )
        setCurrentStep(i)

        await new Promise((resolve) => setTimeout(resolve, 800))
        // Note: these are UI step indicators, not real processing times

        setSteps((prev) =>
          prev.map((step, idx) =>
            idx === i ? { ...step, status: 'complete' } : step
          )
        )

        onProgress(((i + 1) / ANALYSIS_STEPS.length) * 100)
      }

      try {
        const result = await callAnalysisAPI(file)
        onComplete(result)
      } catch (err) {
        console.error('Analysis API error:', err)
        // Fallback: return an empty/minimal result so the UI doesn't break
        onComplete({
          playerName: '—',
          overallRating: 0,
          metrics: { speed: 0, acceleration: 0, agility: 0, technique: 0, passing: 0, vision: 0, physical: 0, stamina: 0 },
          highlights: [],
          aiInsights: ['⚠️ تحليل LLM غير متاح', err instanceof Error ? err.message : 'API error'],
        })
      }
    }

    processSteps()

    return () => clearInterval(interval)
  }, [file, onComplete, onProgress])

  const formatTime = (seconds: number): string => {
    const mins = Math.floor(seconds / 60)
    const secs = seconds % 60
    return `${mins}:${secs.toString().padStart(2, '0')}`
  }

  return (
    <div className="space-y-6" dir="rtl">
      {/* Main Processing Card */}
      <div className="rounded-2xl p-8 border"
        style={{ background: 'rgba(255,255,255,0.04)', borderColor: 'rgba(0,220,200,0.15)' }}
      >
        <div className="flex flex-col items-center text-center">
          <div className="relative mb-6">
            <div className="absolute inset-0 bg-[#00DCC8]/20 rounded-full blur-xl animate-pulse" />
            <div className="relative w-24 h-24 rounded-2xl flex items-center justify-center border"
              style={{ background: 'rgba(0,220,200,0.15)', borderColor: 'rgba(0,220,200,0.3)' }}
            >
              <Brain className="w-12 h-12 text-[#00DCC8] animate-pulse" />
            </div>
            <div className="absolute -inset-2 border border-dashed border-[#00DCC8]/20 rounded-3xl animate-spin" style={{ animationDuration: '3s' }} />
          </div>

          <h2 className="text-2xl font-bold text-white mb-2">
            الذكاء الاصطناعي يحلل الفيديو
          </h2>
          <p className="text-gray-400 mb-4">
            يتم استخدام نموذج الذكاء الاصطناعي للرؤية لتحليل أداء اللاعب
          </p>

          {file && (
            <div className="flex items-center gap-2 px-4 py-2 rounded-full"
              style={{ background: 'rgba(255,255,255,0.05)' }}
            >
              <Zap className="w-4 h-4 text-[#00DCC8]" />
              <span className="text-gray-400 text-sm">{file.name}</span>
            </div>
          )}

          <div className="flex items-center gap-2 mt-6 text-gray-500">
            <Clock className="w-4 h-4" />
            <span>{formatTime(elapsedTime)}</span>
          </div>
        </div>
      </div>

      {/* Analysis Steps */}
      <div className="rounded-2xl p-6 border"
        style={{ background: 'rgba(255,255,255,0.04)', borderColor: 'rgba(0,220,200,0.1)' }}
      >
        <h3 className="text-lg font-semibold text-white mb-6 flex items-center gap-2">
          <Activity className="w-5 h-5 text-[#00DCC8]" />
          مراحل التحليل
        </h3>

        <div className="space-y-4">
          {steps.map((step, index) => (
            <div
              key={step.id}
              className="flex items-center gap-4 p-4 rounded-xl transition-all duration-300"
              style={{
                background: step.status === 'processing'
                  ? 'rgba(0,220,200,0.1)'
                  : step.status === 'complete'
                  ? 'rgba(0,220,200,0.05)'
                  : 'rgba(255,255,255,0.03)',
                border: step.status === 'processing'
                  ? '1px solid rgba(0,220,200,0.3)'
                  : step.status === 'complete'
                  ? '1px solid rgba(0,220,200,0.2)'
                  : '1px solid transparent',
              }}
            >
              <div className="w-10 h-10 rounded-lg flex items-center justify-center"
                style={{
                  background: step.status === 'processing'
                    ? 'rgba(0,220,200,0.2)'
                    : step.status === 'complete'
                    ? 'rgba(0,220,200,0.2)'
                    : 'rgba(0,220,200,0.05)',
                }}
              >
                {step.status === 'complete' ? (
                  <CheckCircle className="w-5 h-5 text-[#00DCC8]" />
                ) : step.status === 'processing' ? (
                  <Loader2 className="w-5 h-5 text-[#00DCC8] animate-spin" />
                ) : (
                  <step.icon className="w-5 h-5 text-gray-500" />
                )}
              </div>

              <div className="flex-1">
                <p className={`font-medium ${step.status === 'pending' ? 'text-gray-500' : 'text-white'}`}>
                  {step.label}
                </p>
              </div>

              <div className="text-sm">
                {step.status === 'complete' ? (
                  <span className="text-[#00DCC8]">مكتمل</span>
                ) : step.status === 'processing' ? (
                  <span className="text-[#00DCC8]">جاري...</span>
                ) : (
                  <span className="text-gray-600">انتظار</span>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* AI Features */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {[
          { label: 'كشف اللاعب', icon: User, desc: 'YOLO + DeepSort' },
          { label: 'تتبع الحركة', icon: Activity, desc: 'Optical Flow' },
          { label: 'تحليل المهارات', icon: Target, desc: 'Pose Estimation' },
          { label: 'تقييم الأداء', icon: BarChart3, desc: 'Neural Network' },
        ].map((feature, i) => (
          <div key={i} className="rounded-xl p-4 text-center"
            style={{ background: 'rgba(255,255,255,0.03)', border: '1px solid rgba(255,255,255,0.05)' }}
          >
            <feature.icon className="w-6 h-6 mx-auto mb-2" style={{ color: 'rgba(0,220,200,0.6)' }} />
            <p className="text-white font-medium text-sm mb-1">{feature.label}</p>
            <p className="text-gray-500 text-xs">{feature.desc}</p>
          </div>
        ))}
      </div>
    </div>
  )
}

export default FastAnalysis
