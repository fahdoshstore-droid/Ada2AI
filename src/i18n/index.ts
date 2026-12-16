/**
 * i18n — Ada2AI (Arabic default, English optional)
 *
 * Arabic text is the key: `t(arabicText)` returns the English entry from ./en.ts
 * when the language is English, and the Arabic text otherwise.
 *
 * `t` is a plain function, so it also works in module-level constants (nav
 * items, labels). That is safe because a language change reloads the page
 * (see setLang): every module re-evaluates with the new language.
 *
 * Adding text: wrap it in t() and add the English entry to en.ts.
 * `npm run check:i18n` fails when an entry is missing or Arabic is left unwrapped.
 */
import { EN } from './en'

export type Lang = 'ar' | 'en'
const STORAGE_KEY = 'ada2ai.lang'

function readLang(): Lang {
  try {
    const v = localStorage.getItem(STORAGE_KEY)
    if (v === 'en' || v === 'ar') return v
  } catch {
    /* storage blocked: fall back to Arabic */
  }
  return 'ar'
}

const current: Lang = readLang()

export function getLang(): Lang {
  return current
}

export function isEn(): boolean {
  return current === 'en'
}

/** "rtl" for Arabic, "ltr" for English: use for dir={dir()} on containers. */
export function dir(): 'rtl' | 'ltr' {
  return current === 'ar' ? 'rtl' : 'ltr'
}

/** Switch language and reload so every module re-reads it. */
export function setLang(lang: Lang): void {
  if (lang === current) return
  try {
    localStorage.setItem(STORAGE_KEY, lang)
  } catch {
    /* storage blocked: the choice can't persist */
    return
  }
  window.location.reload()
}

type Vars = Record<string, string | number | null | undefined>

/** Translate Arabic source text; `{name}` placeholders are filled from vars. */
export function t(ar: string, vars?: Vars): string {
  let out = current === 'en' ? (EN[ar] ?? ar) : ar
  if (vars) {
    for (const [k, v] of Object.entries(vars)) out = out.split(`{${k}}`).join(v == null ? '' : String(v))
  }
  return out
}

/** Locale for dates and numbers. Arabic keeps the site's existing ar-SA format. */
export function locale(): string {
  return current === 'en' ? 'en-US' : 'ar-SA'
}

export function formatDate(value: string | number | Date, opts?: Intl.DateTimeFormatOptions): string {
  const d = value instanceof Date ? value : new Date(value)
  if (Number.isNaN(d.getTime())) return String(value)
  return d.toLocaleDateString(locale(), opts)
}

const TITLES: Record<Lang, string> = {
  ar: 'Ada2AI - منصة تحليل المواهب الرياضية',
  en: 'Ada2AI - Sports Talent Intelligence Platform',
}

/** Sync <html lang/dir> and the tab title with the current language. */
function applyToDocument(): void {
  const html = document.documentElement
  html.lang = current
  html.dir = dir()
  document.title = TITLES[current]
}

applyToDocument()
