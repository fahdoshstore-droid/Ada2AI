import { Link } from "react-router-dom";
import { LanguageToggle } from "../i18n/LanguageToggle";
import { t } from "../i18n";

// English source; Arabic in i18n/ar.ts (rendered through t()).
const sections = [
  {
    title: "Warm up before training",
    intro: "Warming up prepares your body gradually for physical effort.",
    items: [
      "Start with 5–10 minutes of light activity, such as walking or cycling.",
      "Add dynamic movements that suit the workout and the muscles you will train.",
      "Start resistance exercises with light weights, then increase the load gradually.",
      "Avoid going straight to heavy weights without a proper warm-up.",
    ],
  },
  {
    title: "Stretching",
    intro: "Stretching helps improve flexibility and range of motion when done properly.",
    items: [
      "Move slowly and without bouncing.",
      "Static stretches are usually held for 10–30 seconds, depending on the type and your needs.",
      "Never force a muscle or joint into a painful position.",
      "Before training, prefer dynamic movements that suit the activity, and keep static stretching for a proper flexibility routine.",
    ],
  },
  {
    title: "Cool down after training",
    intro: null,
    items: [
      "Lower the intensity gradually, for a time that matches how hard you trained.",
      "Do light stretches if they feel comfortable and suit you.",
      "Remember that stretching does not guarantee injury prevention or remove muscle soreness.",
    ],
  },
];

export function InjuryPrevention() {
  return (
    <div className="min-h-screen bg-ada-navy text-ada-text">
      <header className="border-b border-ada-teal/10 bg-ada-navy/90 px-5 py-4 backdrop-blur sm:px-8">
        <div className="mx-auto flex max-w-6xl items-center justify-between">
          <Link to="/" className="font-display text-xl font-black tracking-tight text-ada-teal">
            Ada2<span className="text-ada-text">Physique</span>
          </Link>
          <div className="flex items-center gap-3">
            <LanguageToggle />
            <Link to="/" className="text-sm font-semibold text-ada-muted hover:text-ada-text">{t("Back to home")}</Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-5 py-12 sm:px-8 sm:py-16">
        <section className="text-center">
          <p className="text-sm font-semibold uppercase tracking-[0.16em] text-ada-teal">{t("Injury prevention & recovery")}</p>
          <h1 className="mt-4 text-3xl font-black leading-tight sm:text-5xl">{t("Preventing injuries and recovering well")}</h1>
          <p className="mx-auto mt-5 max-w-2xl text-lg font-semibold leading-relaxed text-ada-muted">{t("Train mindfully. Prepare your body before you train.")}</p>
        </section>

        <section className="mt-12 rounded-[var(--radius-card)] border border-ada-teal/15 bg-ada-card p-3 shadow-elev-2 sm:p-5" aria-labelledby="infographic-title">
          <h2 id="infographic-title" className="sr-only">{t("Infographic on neck and upper-back pain, stretching exercises and injury prevention")}</h2>
          <a href={`${import.meta.env.BASE_URL}images/injury-prevention-recovery.png`} target="_blank" rel="noreferrer" title={t("Open the infographic at full size")}>
            <img src={`${import.meta.env.BASE_URL}images/injury-prevention-recovery.png`} alt={t("Arabic infographic showing where neck and upper-back pain occurs, warm-up, stretching and mobility exercises, and injury-prevention tips")} className="h-auto w-full rounded-xl" />
          </a>
          <p className="mt-3 text-center text-xs text-ada-muted">{t("Tap the image to open it larger. The infographic is in Arabic.")}</p>
        </section>

        <div className="mt-10 grid gap-5 md:grid-cols-3">
          {sections.map((section) => (
            <section key={section.title} className="rounded-[var(--radius-card)] border border-ada-teal/10 bg-ada-card p-6">
              <h2 className="text-xl font-bold text-ada-teal">{t(section.title)}</h2>
              {section.intro && <p className="mt-4 leading-8 text-ada-text">{t(section.intro)}</p>}
              <ul className="mt-4 list-disc space-y-3 ps-5 leading-8 text-ada-muted">
                {section.items.map((item) => <li key={item}>{t(item)}</li>)}
              </ul>
            </section>
          ))}
        </div>

        <aside className="mt-6 rounded-[var(--radius-card)] border border-ada-warning/40 bg-ada-warning/10 p-6 leading-8" aria-label={t("Health notice")}>
          <h2 className="text-xl font-bold text-ada-warning">{t("Health notice")}</h2>
          <p className="mt-3">{t("If you feel sudden or severe pain, a clear loss of movement, numbness or weakness, stop training and seek a proper medical assessment.")}</p>
          <p className="mt-3 text-sm text-ada-muted">{t("This content is for general awareness. It is not a medical diagnosis or a substitute for a specialist's assessment.")}</p>
        </aside>
      </main>

      <footer className="border-t border-ada-teal/10 px-5 py-8 text-center text-xs text-ada-muted sm:px-8">{t("Ada2Physique — coach-led physique coaching with AI-assisted insights.")}</footer>
    </div>
  );
}
