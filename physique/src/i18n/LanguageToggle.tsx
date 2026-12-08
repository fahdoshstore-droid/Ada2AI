import { setLang, useLang } from "./index";

/** Switches between Arabic and English. Shows the language you would switch to. */
export function LanguageToggle({ className = "" }: { className?: string }) {
  const lang = useLang();
  const next = lang === "ar" ? "en" : "ar";
  return (
    <button
      type="button"
      onClick={() => setLang(next)}
      lang={next}
      aria-label={next === "en" ? "Switch to English" : "التبديل إلى العربية"}
      className={`ada-hairline inline-flex h-10 items-center justify-center rounded-full bg-white/[0.04] px-3.5 text-xs font-semibold text-ada-muted transition hover:bg-white/[0.08] hover:text-ada-text ${className}`}
    >
      {next === "en" ? "English" : "العربية"}
    </button>
  );
}
