import { Languages } from 'lucide-react'
import { getLang, setLang } from './index'

/** Switches between Arabic and English. Shows the language you'd switch TO. */
export function LanguageToggle({ className = '' }: { className?: string }) {
  const toEn = getLang() === 'ar'
  return (
    <button
      type="button"
      onClick={() => setLang(toEn ? 'en' : 'ar')}
      lang={toEn ? 'en' : 'ar'}
      aria-label={toEn ? 'Switch to English' : 'التبديل إلى العربية'}
      className={`inline-flex items-center gap-1.5 rounded-full border border-white/10 px-3 py-1.5 text-xs font-semibold text-ice-muted transition-colors hover:border-teal-prime/40 hover:text-ice-white ${className}`}
    >
      <Languages className="h-3.5 w-3.5" aria-hidden="true" />
      {toEn ? 'English' : 'العربية'}
    </button>
  )
}
