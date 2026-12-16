from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Table, TableStyle
import arabic_reshaper
from bidi.algorithm import get_display

OUT = Path("/Users/fahadalmuhanna/Ada2AI/output/pdf/ada2ai-project-summary-ar.pdf")
FONT = "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"
pdfmetrics.registerFont(TTFont("Arabic", FONT))

def ar(text):
    return get_display(arabic_reshaper.reshape(text))

styles = getSampleStyleSheet()
title = ParagraphStyle("title", parent=styles["Title"], fontName="Arabic", fontSize=22, leading=30, alignment=TA_CENTER, textColor=colors.HexColor("#12304A"), spaceAfter=8)
subtitle = ParagraphStyle("subtitle", parent=styles["Normal"], fontName="Arabic", fontSize=11, leading=17, alignment=TA_CENTER, textColor=colors.HexColor("#587080"), spaceAfter=18)
h1 = ParagraphStyle("h1", parent=styles["Heading1"], fontName="Arabic", fontSize=15, leading=22, alignment=TA_RIGHT, textColor=colors.HexColor("#0D5670"), spaceBefore=10, spaceAfter=7)
body = ParagraphStyle("body", parent=styles["BodyText"], fontName="Arabic", fontSize=10.5, leading=18, alignment=TA_RIGHT, textColor=colors.HexColor("#1E2933"), spaceAfter=5)
small = ParagraphStyle("small", parent=body, fontSize=8.8, leading=14, textColor=colors.HexColor("#52606B"))
cell = ParagraphStyle("cell", parent=body, fontSize=9.2, leading=14, spaceAfter=0)
cell_center = ParagraphStyle("cell_center", parent=cell, alignment=TA_CENTER)

def P(text, style=body):
    return Paragraph(ar(text), style)

def bullet(text):
    return P("• " + text, body)

def section(text):
    return P(text, h1)

def footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#D7E2E8"))
    canvas.line(18 * mm, 14 * mm, 192 * mm, 14 * mm)
    canvas.setFont("Arabic", 8)
    canvas.setFillColor(colors.HexColor("#78909C"))
    canvas.drawCentredString(105 * mm, 8 * mm, ar(f"Ada2AI  •  ملخص المشروع  •  {doc.page}"))
    canvas.restoreState()

doc = SimpleDocTemplate(str(OUT), pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm, topMargin=16 * mm, bottomMargin=20 * mm, title="Ada2AI - ملخص المشروع")
story = [P("Ada2AI", title), P("ملخص المشروع وآخر نقطة توقف", subtitle)]
story += [P("الغرض الأساسي", h1), P("Ada2AI هو نظام ذكاء كروي يحلل مباريات كرة القدم من فيديو حقيقي، ثم يحولها إلى تحليل فني وتكتيكي وتقارير وقصص وسكريبت وبيانات رسومية ولوحة متابعة.")]
story += [P("المسار المستهدف", h1), P("مصدر بث مباشر للدوري البحريني ← استقبال الفيديو ← تحليل لحظي ← تتبع اللاعبين والفرق ← استخراج أدلة وأحداث ← تحليل فني وتكتيكي ← Dashboard ← تقرير نهائي وقصص أسبوعية.")]

story += [section("ما تم إنجازه")]
for x in [
    "تشغيل مباريات حقيقية كاملة باستخدام YOLO وByteTrack وطبقات الذكاء الكروي.",
    "إنشاء مشغل موحد قابل لإعادة الاستخدام في scripts/run_match.py.",
    "إضافة source validation وevidence fusion وTV package وprovenance وحقول UNAVAILABLE.",
    "إنشاء run artifacts تفصيلية مرتبطة بـ run_id، مع دعم الاسترجاع المحلي واللوحة.",
    "إنتاج تقارير عربية وإنجليزية، وقصص، و9 أقسام للسكريبت، وgraphics payload.",
    "اختبارات ناجحة: Backend 59 passed، وفحص TypeScript، وبناء Frontend، وgit diff --check.",
    "الحفاظ على RLS وعدم كشف أو hardcode للأسرار."
]:
    story.append(bullet(x))

story += [section("نتيجة الاختبارات الواقعية")]
data = [
    [P("العنصر", cell_center), P("النتيجة", cell_center)],
    [P("المباراة الكاملة", cell), P("Al Muharraq 2–1 Al Riffa", cell)],
    [P("الإطارات المحللة", cell), P("7,570", cell)],
    [P("المسارات المجهولة", cell), P("25", cell)],
    [P("ملاحظات الكرة الخام", cell), P("239 - غير مؤكدة", cell)],
    [P("الأحداث الخام", cell), P("404 - مع provenance", cell)],
    [P("القصص", cell), P("7", cell)],
    [P("أقسام السكريبت", cell), P("9", cell)]
]
t = Table(data, colWidths=[72 * mm, 94 * mm], repeatRows=1)
t.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0D5670")),
    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#C7D6DE")),
    ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#F7FAFC")),
    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ("LEFTPADDING", (0, 0), (-1, -1), 7), ("RIGHTPADDING", (0, 0), (-1, -1), 7)
]))
story.append(t)

story += [PageBreak(), section("ما تم اكتشافه")]
for x in [
    "مصدر 640×360 لا يكفي لاكتشاف الكرة بشكل موثوق.",
    "المعايرة المكانية لا يمكن اعتمادها من المصدر الحالي.",
    "لا يجوز ربط track_id باسم لاعب حقيقي دون دليل هوية.",
    "أحداث CV وحدها لا تعامل كأحداث مؤكدة دون أدلة كافية.",
    "يجب فصل VERIFIED وDERIVED وHEURISTIC وMODEL_ESTIMATE وLLM_INTERPRETATION وUNAVAILABLE."
]:
    story.append(bullet(x))

story += [P("حالة المشروع وآخر نقطة توقف", title)]
story += [section("الحالة الحالية"), P("الحالة الحالية: PILOT READY. النظام قابل للتشغيل التجريبي على مباريات حقيقية، لكنه ليس Production Ready بعد.")]
story += [section("آخر نقطة توقف"), P("تم تحويل التركيز من البحث عن API إحصائيات إلى الهدف الأساسي: تحليل مباراة الدوري البحريني مباشرة من بث حي.")]
for x in [
    "API-Football أو Sportmonks مصادر بيانات مساعدة وليست مصدر الفيديو.",
    "العائق الرئيسي هو الحصول على بث مباشر مصرح به وقابل للمعالجة آلياً.",
    "المطلوب مصدر بصيغة HLS أو RTMP أو SRT أو RTSP، أو تكامل رسمي يوفر تغذية قابلة للقراءة.",
    "رابط المشاهدة العادي أو الاشتراك الشخصي لا يضمن إمكانية تمرير البث إلى Ada2AI.",
    "لم يتم بعد ربط بث مباشر حقيقي من الدوري البحريني أو تنفيذ تحليل live end-to-end على بث رسمي."
]:
    story.append(bullet(x))

story += [section("ما الذي نحتاجه من مالك البث؟")]
for x in [
    "رابط بث قابل للمعالجة أو تغذية فيديو مخصصة.",
    "تصريح استخدام البث في التحليل الآلي.",
    "الدقة ومعدل الإطارات والتأخير المتوقع.",
    "طريقة المصادقة ومدة صلاحية الرابط.",
    "قائمة البطولات والمباريات المشمولة."
]:
    story.append(bullet(x))

story += [section("الخطوة التالية"), P("الحصول على مصدر بث رسمي لمباراة واحدة من الدوري البحريني، ثم اختباره على مسار Ada2AI الحالي قبل التوسع إلى بقية المباريات.")]
story += [P("بعد توفر المصدر: Bahrain Live Broadcast ← Live Ingestion ← Chunked CV Analysis ← Real-Time Intelligence ← Dashboard ← Post-Match Report ← Stories / Script / Graphics.")]
OUT.parent.mkdir(parents=True, exist_ok=True)
doc.build(story, onFirstPage=footer, onLaterPages=footer)
print(OUT)
