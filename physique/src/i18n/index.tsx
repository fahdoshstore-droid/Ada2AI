/**
 * Ada2Physique i18n — Arabic (default) and English.
 *
 * English text is the key. `t(englishText)` returns the Arabic entry from ./ar.ts when the
 * language is Arabic, and the English text otherwise. `t` is a plain function, so it
 * works in components, hooks and module helpers alike; on a language change the app
 * is re-mounted (see main.tsx) so every call re-runs.
 *
 * Adding text: wrap it in t() and add the Arabic entry to ar.ts.
 * `npm run check:i18n` fails when an entry is missing or raw text is left in JSX.
 */
import { useEffect, useState, type ReactNode } from "react";
import { AR } from "./ar";

export type Lang = "ar" | "en";

const STORAGE_KEY = "ada2physique.lang";
const TITLES: Record<Lang, string> = {
  ar: "أدائي فيزيك — منصة كمال الأجسام بالذكاء الاصطناعي",
  en: "Ada2Physique — AI Bodybuilding Intelligence",
};

function readSaved(): Lang | null {
  try {
    const v = localStorage.getItem(STORAGE_KEY);
    return v === "ar" || v === "en" ? v : null;
  } catch {
    return null;
  }
}

let current: Lang = readSaved() ?? "ar";
const listeners = new Set<(l: Lang) => void>();

function applyToDocument(lang: Lang) {
  const html = document.documentElement;
  html.lang = lang;
  html.dir = lang === "ar" ? "rtl" : "ltr";
  document.title = TITLES[lang];
}

applyToDocument(current);

export function getLang(): Lang {
  return current;
}

export function setLang(lang: Lang) {
  if (lang === current) return;
  current = lang;
  try {
    localStorage.setItem(STORAGE_KEY, lang);
  } catch {
    /* storage blocked — the choice lasts for this visit only */
  }
  applyToDocument(lang);
  listeners.forEach((fn) => fn(lang));
}

/** Translate English source text. `{name}` placeholders are filled from `vars`. */
export function t(text: string, vars?: Record<string, string | number>): string {
  let out = current === "ar" ? AR[text] ?? text : text;
  if (vars) out = out.replace(/\{(\w+)\}/g, (m, k: string) => (k in vars ? String(vars[k]) : m));
  return out;
}

/** BCP-47 locale for Intl formatting. Arabic uses Latin digits to match the numeric UI. */
export function locale(): string {
  return current === "ar" ? "ar-SA-u-nu-latn" : "en-US";
}

export function formatDate(value: string | number | Date, opts?: Intl.DateTimeFormatOptions): string {
  const d = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleDateString(locale(), opts ?? { year: "numeric", month: "short", day: "numeric" });
}

export function formatDateTime(value: string | number | Date): string {
  const d = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleString(locale(), { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

export function formatNumber(n: number, opts?: Intl.NumberFormatOptions): string {
  return n.toLocaleString(locale(), opts);
}

export function useLang(): Lang {
  const [lang, set] = useState<Lang>(current);
  useEffect(() => {
    listeners.add(set);
    return () => {
      listeners.delete(set);
    };
  }, []);
  return lang;
}

/** Applies the language to <html> and re-renders its children (keyed by language) on change. */
export function LanguageProvider({ children }: { children: (lang: Lang) => ReactNode }) {
  const lang = useLang();
  useEffect(() => {
    applyToDocument(lang);
  }, [lang]);
  return <>{children(lang)}</>;
}
