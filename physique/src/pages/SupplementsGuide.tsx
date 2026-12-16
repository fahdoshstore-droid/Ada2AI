import { Link } from "react-router-dom";

const supplementSections = [
  {
    title: "Whey Protein | بروتين مصل الحليب",
    body: "بروتين مصل الحليب هو مصدر بروتين يُستخلص من الحليب، ويمكن أن يساعد على تلبية احتياجك اليومي من البروتين. استخدامه اختياري إذا كنت تحصل على كمية كافية من الطعام. إذا كان لديك حساسية من الحليب أو حالة صحية ذات صلة، فاستشر مختصًا مناسبًا.",
  },
  {
    title: "Creatine Monohydrate | كرياتين مونوهيدرات",
    body: "للكرياتين دور مدروس في دعم القوة والجهد البدني عالي الشدة والمتكرر. الجرعة اليومية الشائعة المدروسة للبالغين هي 3–5 غرامات. الانتظام أهم من بروتوكولات التدوير المعقدة، وقد تحدث زيادة أولية في وزن الماء. استشر مختصًا صحيًا إذا كنت مصابًا بمرض كلوي أو حالة صحية ذات صلة أو لديك مخاوف بشأن الأدوية.",
  },
  {
    title: "Caffeine | الكافيين",
    body: "قد يساعد الكافيين على اليقظة والأداء أثناء التمرين، لكن الحساسية له تختلف بين الأشخاص. من آثاره المحتملة اضطراب النوم والقلق وخفقان القلب واضطراب المعدة. تجنّبه قريبًا من وقت النوم، ولا ترفع الجرعات أو تجمع عدة منتجات منبّهة.",
  },
  {
    title: "Vitamins & Minerals | الفيتامينات والمعادن",
    body: "قد تساعد المكملات على معالجة نقص غذائي محدد، لكن الأكثر ليس دائمًا أفضل. تجنّب الجرعات العالية دون سبب مناسب أو استشارة مهنية.",
  },
];

const myths = [
  ["مسحوق البروتين ضروري لبناء العضلات.", "غير صحيح: يمكن الحصول على البروتين الكافي من الطعام."],
  ["الكرياتين من الستيرويدات البنائية.", "غير صحيح: الكرياتين مكمل مختلف وليس ستيرويدًا بنائيًا."],
  ["المكملات تعوّض ضعف التدريب أو سوء التغذية أو قلة النوم.", "غير صحيح: لا تعوّض أساسيات التدريب والغذاء والنوم."],
  ["كلما زادت المكملات تحسنت النتائج تلقائيًا.", "غير صحيح: الفائدة تعتمد على الحاجة والسياق والجودة."],
  ["يوجد مكمل يضمن خسارة الدهون أو زيادة العضلات.", "غير صحيح: لا يوجد مكمل يضمن هذه النتائج لكل شخص."],
];

export function SupplementsGuide() {
  return (
    <div dir="rtl" className="min-h-screen bg-ada-navy text-ada-text">
      <header className="border-b border-ada-teal/10 bg-ada-navy/90 px-5 py-4 backdrop-blur sm:px-8">
        <div className="mx-auto flex max-w-6xl items-center justify-between">
          <Link to="/" className="font-display text-xl font-black tracking-tight text-ada-teal">Ada2<span className="text-ada-text">Physique</span></Link>
          <Link to="/" className="text-sm font-semibold text-ada-muted hover:text-ada-text">العودة للرئيسية</Link>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-5 py-12 sm:px-8 sm:py-16">
        <section className="text-center">
          <p className="text-sm font-semibold uppercase tracking-[0.16em] text-ada-teal">Supplements Education</p>
          <h1 className="mt-4 text-3xl font-black leading-tight sm:text-5xl">دليل المكملات الغذائية</h1>
          <p className="mx-auto mt-5 max-w-2xl text-lg font-semibold leading-8 text-ada-muted">افهم المكملات، واستخدمها بوعي لدعم أهدافك الرياضية.</p>
          <p className="mx-auto mt-4 max-w-2xl rounded-xl border border-ada-teal/15 bg-ada-card px-5 py-4 text-sm leading-7 text-ada-text">المكملات تُكمّل التغذية والتمرين والنوم، ولا تحل محل أي منها.</p>
        </section>

        <section className="mt-10 grid gap-5 md:grid-cols-2" aria-label="أنواع المكملات">
          {supplementSections.map((section) => (
            <article key={section.title} className="rounded-[var(--radius-card)] border border-ada-teal/10 bg-ada-card p-6">
              <h2 className="text-xl font-bold leading-8 text-ada-teal">{section.title}</h2>
              <p className="mt-4 leading-8 text-ada-muted">{section.body}</p>
            </article>
          ))}
        </section>

        <section className="mt-8" aria-labelledby="myths-title">
          <h2 id="myths-title" className="text-2xl font-bold">خرافات شائعة: الحقيقة مقابل الخرافة</h2>
          <div className="mt-5 grid gap-4 md:grid-cols-2">
            {myths.map(([myth, fact]) => (
              <article key={myth} className="rounded-[var(--radius-card)] border border-ada-teal/10 bg-ada-card p-5">
                <p className="font-semibold leading-7 text-ada-text"><span className="text-ada-red">خرافة:</span> {myth}</p>
                <p className="mt-3 leading-7 text-ada-muted"><span className="font-semibold text-ada-teal">الحقيقة:</span> {fact}</p>
              </article>
            ))}
          </div>
        </section>

        <aside className="mt-8 rounded-[var(--radius-card)] border border-ada-warning/40 bg-ada-warning/10 p-6 leading-8" aria-label="تنبيه السلامة">
          <h2 className="text-xl font-bold text-ada-warning">تنبيه السلامة</h2>
          <ul className="mt-3 list-disc space-y-2 pe-5">
            <li>هذه الصفحة معلومات تعليمية عامة، ولا تشخّص الأمراض أو تعالجها أو تمنعها.</li>
            <li>تحقق من جودة المنتج ووضوح قائمة المكونات.</li>
            <li>استشر مختصًا صحيًا مؤهلًا إذا كنتِ حاملًا، أو دون 18 عامًا، أو تدير حالة صحية، أو تتناول أدوية.</li>
            <li>أوقف استخدام المكمل واطلب المشورة الطبية المناسبة إذا ظهرت أعراض مقلقة.</li>
          </ul>
        </aside>
      </main>

      <footer className="border-t border-ada-teal/10 px-5 py-8 text-center text-xs text-ada-muted">Ada2Physique — coach-led physique coaching with AI-assisted insights.</footer>
    </div>
  );
}
