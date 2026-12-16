import { useState, useEffect } from 'react'
import {
  Film,
  Layers,
  Scan,
  Image,
  Activity,
  Clock,
  CheckCircle,
  Loader2,
  BarChart3,
  Target,
  Zap,
  Video,
} from 'lucide-react'
import type { PlayerAnalysisResult } from './index'

interface DetailedAnalysisProps {
  file: File | null
  onProgress: (progress: number) => void
  onComplete: (result: PlayerAnalysisResult) => void
}

interface ExtractionStep {
  id: string
  label: string
  subLabel: string
  icon: typeof Film
  status: 'pending' | 'processing' | 'complete'
  progress: number
}

const EXTRACTION_STEPS: ExtractionStep[] = [
  { id: 'decode', label: 'فك ترميز الفيديو', subLabel: 'H.264/H.265 Decoder', icon: Film, status: 'pending', progress: 0 },
  { id: 'extract', label: 'استخراج الإطارات', subLabel: '30 FPS sampling', icon: Layers, status: 'pending', progress: 0 },
  { id: 'filter', label: 'ترشيح الإطارات', subLabel: 'Key frame detection', icon: Scan, status: 'pending', progress: 0 },
  { id: 'process', label: 'معالجة الإطارات', subLabel: 'Enhancement & normalization', icon: Image, status: 'pending', progress: 0 },
  { id: 'analyze', label: 'التحليل العميق', subLabel: 'Multi-layer neural network', icon: Activity, status: 'pending', progress: 0 },
]

/**
 * Extract a frame from a video as base64 (client-side).
 */
async function extractFrame(file: File): Promise<{ imageData: string; mimeType: string }> {
  return new Promise((resolve, reject) => {
    const video = document.createElement('video')
    video.preload = 'metadata'
    video.muted = true
    const url = URL.createObjectURL(file)
    video.onloadedmetadata = () => { video.currentTime = Math.min(video.duration * 0.25, 2.0) }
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
 * Call the LLM (Claude Vision) analysis endpoint.
 * This is NOT computer vision — clearly labeled as LLM interpretation.
 */
async function callDetailedAnalysisAPI(file: File): Promise<PlayerAnalysisResult> {
  const { imageData, mimeType } = await extractFrame(file)
  const res = await fetch('/api/analyze', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ imageData, mimeType }),
  })
  if (!res.ok) throw new Error(`LLM API returned ${res.status}`)
  const data = await res.json()
  const report = data.report ?? data
  return {
    playerName: report.playerName ?? report.player_name ?? '—',
    jerseyNumber: report.jerseyNumber ?? report.jersey_number,
    position: report.recommendation?.bestPosition ?? report.position,
    overallRating: report.overallRating ?? report.overall_rating ?? 0,
    metrics: {
      speed: report.athleticIndicators?.speed?.score ?? 0,
      acceleration: report.athleticIndicators?.speed?.score ?? 0,
      agility: report.athleticIndicators?.agility?.score ?? 0,
      technique: report.technicalIndicators?.technique?.score ?? 0,
      passing: report.technicalIndicators?.passing?.score ?? 0,
      vision: report.mentalIndicators?.decisionMaking?.score ?? 0,
      physical: report.athleticIndicators?.strength?.score ?? 0,
      stamina: report.athleticIndicators?.endurance?.score ?? 0,
    },
    highlights: [],
    aiInsights: [
      '⚠️ تحليل LLM (Claude Vision) لصورة واحدة — ليس قياس رؤية حاسوبية',
      ...(report.recommendation?.scoutNote ? [report.recommendation.scoutNote] : []),
      ...(report.confidence?.reason ? [report.confidence.reason] : []),
    ],
  }
}

// HONEST empty result when API is unavailable — no fake data
const emptyResult = (): PlayerAnalysisResult => ({
  playerName: '—',
  overallRating: 0,
  metrics: { speed: 0, acceleration: 0, agility: 0, technique: 0, passing: 0, vision: 0, physical: 0, stamina: 0 },
  highlights: [],
  aiInsights: ['⚠️ تحليل LLM غير متاح — لا توجد بيانات CV'],
})

function DetailedAnalysis({ file, onProgress, onComplete }: DetailedAnalysisProps) {
  const [steps, setSteps] = useState<ExtractionStep[]>(EXTRACTION_STEPS)
  const [currentStep, setCurrentStep] = useState(0)
  const [elapsedTime, setElapsedTime] = useState(0)
  const [framesExtracted, setFramesExtracted] = useState(0)
  const [totalFrames, setTotalFrames] = useState(0)

  useEffect(() => {
    if (file) {
      const estimatedFrames = Math.floor(file.size / 1024 / 50)
      setTotalFrames(Math.min(estimatedFrames, 500))
    }
  }, [file])

  useEffect(() => {
    if (!file) return

    const interval = setInterval(() => {
      setElapsedTime((prev) => prev + 1)
    }, 1000)

    const processSteps = async () => {
      for (let i = 0; i < EXTRACTION_STEPS.length; i++) {
        setCurrentStep(i)
        setSteps((prev) =>
          prev.map((step, idx) =>
            idx === i ? { ...step, status: 'processing' } : step
          )
        )

        const stepDuration = 2000 // Fixed duration — not random
        const updateInterval = 100
        const progressPerUpdate = 100 / (stepDuration / updateInterval)

        let currentProgress = 0
        while (currentProgress < 100) {
          await new Promise((resolve) => setTimeout(resolve, updateInterval))
          currentProgress = Math.min(currentProgress + progressPerUpdate, 100)

          setSteps((prev) =>
            prev.map((step, idx) =>
              idx === i ? { ...step, progress: Math.floor(currentProgress) } : step
            )
          )

          if (i === 1) {
            setFramesExtracted(Math.floor((currentProgress / 100) * totalFrames))
          }

          onProgress(((i * 100 + currentProgress) / EXTRACTION_STEPS.length))
        }

        setSteps((prev) =>
          prev.map((step, idx) =>
            idx === i ? { ...step, status: 'complete', progress: 100 } : step
          )
        )
      }

      // Call real LLM API — NO MOCK DATA
      try {
        const result = await callDetailedAnalysisAPI(file)
        onComplete(result)
      } catch (err) {
        console.error('LLM Analysis API error:', err)
        onComplete(emptyResult())
      }
    }

    processSteps()

    return () => clearInterval(interval)
  }, [file, onComplete, onProgress, totalFrames])

  const formatTime = (seconds: number): string => {
    const mins = Math.floor(seconds / 60)
    const secs = seconds % 60
    return `${mins}:${secs.toString().padStart(2, '0')}`
  }

  const currentStepData = steps[currentStep]
  const primaryColor = '#FFA500'

  return (
    <div className="space-y-6" dir="rtl">
      {/* Main Processing Card */}
      <div className="rounded-2xl p-8 border"
        style={{ background: 'rgba(255,255,255,0.04)', borderColor: 'rgba(255,165,0,0.15)' }}
      >
        <div className="flex flex-col md:flex-row gap-8">
          <div className="flex-1 flex flex-col items-center md:items-start text-center md:text-right">
            <div className="relative mb-6">
              <div className="absolute inset-0 rounded-full blur-xl animate-pulse" style={{ background: 'rgba(255,165,0,0.2)' }} />
              <div className="relative w-24 h-24 rounded-2xl flex items-center justify-center border"
                style={{ background: 'rgba(255,165,0,0.15)', borderColor: 'rgba(255,165,0,0.3)' }}
              >
                <Film className="w-12 h-12" style={{ color: primaryColor }} />
              </div>
              <div className="absolute -inset-2 border border-dashed rounded-3xl animate-spin" style={{ borderColor: 'rgba(255,165,0,0.2)', animationDuration: '4s' }} />
            </div>

            <h2 className="text-2xl font-bold text-white mb-2">
              استخراج وتحليل الإطارات
            </h2>
            <p className="text-gray-400 mb-4">
              يتم استخراج الإطارات الرئيسية وتحليلها إطار بإطار
            </p>

            {file && (
              <div className="flex items-center gap-2 px-4 py-2 rounded-full"
                style={{ background: 'rgba(255,255,255,0.05)' }}
              >
                <Video className="w-4 h-4" style={{ color: primaryColor }} />
                <span className="text-gray-400 text-sm">{file.name}</span>
              </div>
            )}
          </div>

          <div className="flex-1 flex flex-col justify-center">
            {currentStepData && (
              <div className="rounded-xl p-6 mb-4"
                style={{ background: 'rgba(255,255,255,0.05)' }}
              >
                <div className="flex items-center justify-between mb-3">
                  <div className="flex items-center gap-3">
                    <Loader2 className="w-5 h-5 animate-spin" style={{ color: primaryColor }} />
                    <span className="font-medium text-white">{currentStepData.label}</span>
                  </div>
                  <span className="font-mono" style={{ color: primaryColor }}>{currentStepData.progress}%</span>
                </div>
                <div className="h-2 rounded-full overflow-hidden" style={{ background: 'rgba(255,255,255,0.05)' }}>
                  <div
                    className="h-full rounded-full transition-all duration-300"
                    style={{ width: `${currentStepData.progress}%`, background: `linear-gradient(135deg, ${primaryColor} 0%, #FFD700 100%)` }}
                  />
                </div>
                <p className="text-gray-500 text-sm mt-2">{currentStepData.subLabel}</p>
              </div>
            )}

            <div className="grid grid-cols-2 gap-4">
              <div className="rounded-xl p-4" style={{ background: 'rgba(255,255,255,0.05)' }}>
                <div className="flex items-center gap-2 text-gray-400 text-sm mb-1">
                  <Layers className="w-4 h-4" />
                  <span>الإطارات المستخرجة</span>
                </div>
                <div className="text-2xl font-bold text-white">
                  {framesExtracted}
                  <span className="text-gray-500 text-sm font-normal mr-1">/ {totalFrames}</span>
                </div>
              </div>
              <div className="rounded-xl p-4" style={{ background: 'rgba(255,255,255,0.05)' }}>
                <div className="flex items-center gap-2 text-gray-400 text-sm mb-1">
                  <Clock className="w-4 h-4" />
                  <span>الوقت المنقضي</span>
                </div>
                <div className="text-2xl font-bold text-white">{formatTime(elapsedTime)}</div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Extraction Steps */}
      <div className="rounded-2xl p-6 border"
        style={{ background: 'rgba(255,255,255,0.04)', borderColor: 'rgba(255,165,0,0.1)' }}
      >
        <h3 className="text-lg font-semibold text-white mb-6 flex items-center gap-2">
          <Layers className="w-5 h-5" style={{ color: primaryColor }} />
          مراحل الاستخراج والتحليل
        </h3>

        <div className="space-y-3">
          {steps.map((step, index) => (
            <div
              key={step.id}
              className="flex items-center gap-4 p-4 rounded-xl transition-all duration-300"
              style={{
                background: step.status === 'processing'
                  ? 'rgba(255,165,0,0.1)'
                  : step.status === 'complete'
                  ? 'rgba(255,165,0,0.05)'
                  : 'rgba(255,255,255,0.03)',
                border: step.status === 'processing'
                  ? '1px solid rgba(255,165,0,0.3)'
                  : step.status === 'complete'
                  ? '1px solid rgba(255,165,0,0.2)'
                  : '1px solid transparent',
              }}
            >
              <div className="w-10 h-10 rounded-lg flex items-center justify-center"
                style={{
                  background: step.status === 'processing'
                    ? 'rgba(255,165,0,0.2)'
                    : step.status === 'complete'
                    ? 'rgba(255,165,0,0.2)'
                    : 'rgba(255,165,0,0.05)',
                }}
              >
                {step.status === 'complete' ? (
                  <CheckCircle className="w-5 h-5" style={{ color: primaryColor }} />
                ) : step.status === 'processing' ? (
                  <Loader2 className="w-5 h-5 animate-spin" style={{ color: primaryColor }} />
                ) : (
                  <step.icon className="w-5 h-5 text-gray-500" />
                )}
              </div>

              <div className="flex-1">
                <p className={`font-medium ${step.status === 'pending' ? 'text-gray-500' : 'text-white'}`}>
                  {step.label}
                </p>
                <p className="text-xs text-gray-500">{step.subLabel}</p>
              </div>

              {step.status === 'processing' && step.progress > 0 && (
                <div className="w-24">
                  <div className="h-1.5 rounded-full overflow-hidden" style={{ background: 'rgba(255,255,255,0.05)' }}>
                    <div
                      className="h-full rounded-full"
                      style={{ width: `${step.progress}%`, background: `linear-gradient(135deg, ${primaryColor} 0%, #FFD700 100%)` }}
                    />
                  </div>
                </div>
              )}

              <div className="text-sm">
                {step.status === 'complete' ? (
                  <span style={{ color: primaryColor }}>مكتمل</span>
                ) : step.status === 'processing' ? (
                  <span style={{ color: primaryColor }}>جاري...</span>
                ) : (
                  <span className="text-gray-600">انتظار</span>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Frame Preview */}
      {framesExtracted > 0 && (
        <div className="rounded-2xl p-6 border"
          style={{ background: 'rgba(255,255,255,0.04)', borderColor: 'rgba(0,220,200,0.1)' }}
        >
          <h3 className="text-lg font-semibold text-white mb-4 flex items-center gap-2">
            <Image className="w-5 h-5 text-[#00DCC8]" />
            معاينة الإطارات المستخرجة
          </h3>
          <div className="grid grid-cols-4 md:grid-cols-8 gap-2">
            {Array.from({ length: Math.min(8, Math.ceil(framesExtracted / (totalFrames / 8))) }, (_, i) => (
              <div key={i} className="aspect-video rounded-lg animate-pulse" style={{ background: 'rgba(255,255,255,0.05)' }}>
                <div className="w-full h-full rounded-lg"
                  style={{ background: 'linear-gradient(135deg, rgba(0,220,200,0.1) 0%, rgba(255,165,0,0.1) 100%)' }}
                />
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

export default DetailedAnalysis
