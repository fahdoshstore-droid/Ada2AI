import { Link } from "react-router-dom";

const sections = [
  {
    title: "الأساس قبل المكمّل",
    intro: "المكمّلات تكمّل النظام ولا تعوّضه.",
    items: [
      "الأكل الكافي والبروتين من مصادر طبيعية يأتيان أولًا.",
      "النوم الجيد والتمرين المنتظم لهما أثر أكبر من أي مكمّل.",
      "إذا كان أكلك يغطي احتياجك، قد لا تحتاج مكمّلًا أصلًا.",
    ],
  },
  {
    title: "مكمّلات شائعة",
    intro: "هذه أكثر المكمّلات استخدامًا بين المتدربين.",
    items: [
      "بروتين الواي: طريقة سهلة لإكمال البروتين اليومي عند الحاجة.",
      "الكرياتين: من أكثر المكمّلات دراسةً لدعم القوة والأداء.",
      "الكافيين: قد يساعد على النشاط قبل التمرين، مع الانتباه للنوم.",
      "الفيتامينات والمعادن: عند وجود نقص يحدده فحص أو مختص.",
    ],
  },
  {
    title: "الاستخدام الآمن",
    intro: null,
    items: [
      "الكمية والتوقيت يحددهما مدربك في خطة التغذية.",
      "اختر منتجات من مصادر موثوقة ومسجّلة رسميًا.",
      "لا تجمع عدة منتجات منبّهة في نفس الوقت.",
      "أوقف أي منتج يسبب لك أعراضًا غير معتادة.",
    ],
  },
];

export function SupplementsGuide() {
  return (
    <div dir="rtl" className="min-h-screen bg-ada-navy text-ada-text">
      <header className="border-b border-ada-teal/10 bg-ada-navy/90 px-5 py-4 backdrop-blur sm:px-8">
        <div className="mx-auto flex max-w-6xl items-center justify-between">
          <Link to="/" className="font-display text-xl font-black tracking-tight text-ada-teal">
            Ada2<span className="text-ada-text">Physique</span>
          </Link>
          <Link to="/" className="text-sm font-semibold text-ada-muted hover:text-ada-text">العودة للرئيسية</Link>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-5 py-12 sm:px-8 sm:py-16">
        <section className="text-center">
          <p className="text-sm font-semibold uppercase tracking-[0.16em] text-ada-teal">Supplements Guide</p>
          <h1 className="mt-4 text-3xl font-black leading-tight sm:text-5xl">دليل المكمّلات</h1>
          <p className="mx-auto mt-5 max-w-2xl text-lg font-semibold leading-relaxed text-ada-muted">الأكل أولًا، والمكمّل حسب خطة مدربك.</p>
        </section>

        <div className="mt-12 grid gap-5 md:grid-cols-3">
          {sections.map((section) => (
            <section key={section.title} className="rounded-[var(--radius-card)] border border-ada-teal/10 bg-ada-card p-6">
              <h2 className="text-xl font-bold text-ada-teal">{section.title}</h2>
              {section.intro && <p className="mt-4 leading-8 text-ada-text">{section.intro}</p>}
              <ul className="mt-4 list-disc space-y-3 pe-5 leading-8 text-ada-muted">
                {section.items.map((item) => <li key={item}>{item}</li>)}
              </ul>
            </section>
          ))}
        </div>

        <aside className="mt-6 rounded-[var(--radius-card)] border border-ada-warning/40 bg-ada-warning/10 p-6 leading-8" aria-label="تنبيه صحي">
          <h2 className="text-xl font-bold text-ada-warning">تنبيه صحي</h2>
          <p className="mt-3">إذا كانت عندك حالة صحية أو تستخدم أدوية، استشر الطبيب أو الصيدلي قبل أي مكمّل.</p>
          <p className="mt-3 text-sm text-ada-muted">المحتوى للتوعية العامة ولا يُعد وصفة طبية أو بديلًا عن تقييم المختص.</p>
        </aside>
      </main>

      <footer className="border-t border-ada-teal/10 px-5 py-8 text-center text-xs text-ada-muted sm:px-8">Ada2Physique — coach-led physique coaching with AI-assisted insights.</footer>
    </div>
  );
}
