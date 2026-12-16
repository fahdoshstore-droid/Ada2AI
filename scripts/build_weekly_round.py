#!/usr/bin/env python3
"""Build a weekly Arabic/English football TV harvest from persisted match reports.

Never re-runs vision. Never fabricates football data. Never writes secrets.
"""
from __future__ import annotations

import argparse
import asyncio
import html
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

from football_intelligence.season_corpus import persist_reports, load_corpus, DEFAULT_CORPUS_DIR
from football_intelligence.season_intelligence import SeasonIntelligenceEngine
from football_intelligence.weekly_round import build_weekly_package, SCRIPT_SECTIONS, loc_player, loc_team
from football_intelligence.editorial_engine import EditorialEngine
from football_intelligence.graphics_data import GraphicsDataGenerator
from football_intelligence.tv_package import build_weekly_tv_package
from football_intelligence.ai_reconstruction import AIReconstructionEngine

DEFAULT_MATCHES = [
    ROOT / "reports/match-analysis/muharraq-ahli-Na968RLiKoQ/match-intelligence-report.json",
    ROOT / "reports/match-analysis/muharraq-riffa-lhJX-605nkY/match-intelligence-report.json",
    ROOT / "reports/match-analysis/city-liverpool-05ny1bmo-Kk/match-intelligence-report.json",
    ROOT / "reports/match-analysis/bahrain-saudi-mdNkud69R7o/match-intelligence-report.json",
]


def esc(value):
    return html.escape("" if value is None else str(value))


CSS = """
body{background:#071321;color:#eaf2ff;font:16px/1.7 Arial,sans-serif;margin:0}
main{max-width:1080px;margin:auto;padding:36px}
section{background:#101f33;border:1px solid #2b4869;border-radius:14px;padding:24px;margin:22px 0}
h1{font-size:32px;margin:0 0 8px}
h2{color:#8fc5ff;border-bottom:1px solid #315271;padding-bottom:8px}
h3{color:#dbeaff}
.hero{display:flex;justify-content:space-around;align-items:center;font-size:22px;padding:22px;background:#0c1a2c;border-radius:12px;margin:10px 0}
.hero strong{font-size:36px;color:#fff}
.cards,.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px}
.card{background:#0c1a2c;border:1px solid #294866;border-radius:10px;padding:16px}
.note{color:#aabdd3;font-size:13px}
table{border-collapse:collapse;width:100%;margin:12px 0}
th,td{border:1px solid #375575;padding:10px;text-align:start}
th{background:#19334e;color:#bfe0ff}
.kicker{color:#8fc5ff;letter-spacing:.08em;font-size:13px;text-transform:uppercase}
"""


def render_html(package: dict, lang: str) -> str:
    ar = lang == "ar"
    loc = (package.get("localized") or {}).get("ar") or {}
    title = loc.get("title") if ar else (package.get("round") or {}).get("label_en") or "Weekly round"
    exec_sum = package.get("executive_summary_ar") if ar else package.get("executive_summary")
    verdict = package.get("final_analyst_verdict_ar") if ar else package.get("final_analyst_verdict")
    harvest = package.get("harvest") or {}
    standout = harvest.get("standout_player") or {}
    coach = harvest.get("coach_decision") or {}
    season = harvest.get("season_note") or {}
    matches = package.get("matches") or []
    result_rows = []
    for row in matches:
        home = row.get("home_ar") if ar else row.get("home")
        away = row.get("away_ar") if ar else row.get("away")
        meta = row.get("setting_ar") if ar else row.get("setting")
        result_rows.append(
            "<tr>"
            f"<td>{esc(home)} — {esc(away)}</td>"
            f"<td>{esc(row.get('score') or '')}</td>"
            f"<td>{esc(row.get('halftime') or '')}</td>"
            f"<td>{esc(meta or '')}</td>"
            "</tr>"
        )
    result_headers = (
        "<tr><th>المباراة</th><th>النتيجة</th><th>الاستراحة</th><th>الإطار</th></tr>"
        if ar else
        "<tr><th>Match</th><th>Score</th><th>HT</th><th>Setting</th></tr>"
    )
    results_table = f"<table><thead>{result_headers}</thead><tbody>{''.join(result_rows)}</tbody></table>" if result_rows else ""
    mismatch_rows = []
    for row in harvest.get("possession_mismatches") or []:
        poss = row.get("possession") or {}
        mismatch_rows.append(
            "<tr>"
            f"<td>{esc(loc_team(row.get('possessor'), ar=ar))}</td>"
            f"<td>{esc(loc_team(row.get('winner'), ar=ar))}</td>"
            f"<td>{esc(row.get('score') or '')}</td>"
            "</tr>"
        )
    mismatch_table = ""
    if mismatch_rows:
        mh = "<tr><th>استحواذ أعلى</th><th>الفائز</th><th>النتيجة</th></tr>" if ar else "<tr><th>More of the ball</th><th>Winner</th><th>Score</th></tr>"
        mismatch_table = f"<table><thead>{mh}</thead><tbody>{''.join(mismatch_rows)}</tbody></table>"
    player_html = ""
    if standout:
        name = loc_player(standout.get("player"), ar=ar)
        team = loc_team(standout.get("team"), ar=ar)
        bits = [f"<h3>{esc(name)} — {esc(team)}</h3>"]
        if standout.get("goals"):
            bits.append(f"<p>{esc(standout.get('goals'))} {'أهداف' if ar else 'goals'}</p>")
        if standout.get("rating_title"):
            bits.append(f"<p>{'تقييم' if ar else 'Rating'} {esc(standout.get('rating_title'))}</p>")
        player_html = "".join(bits)
    coach_html = coach.get("copy_ar") if ar else coach.get("copy_en")
    season_html = season.get("copy_ar") if ar else season.get("copy_en")
    recon_html = []
    for rec in package.get("reconstructions") or []:
        recon_html.append(
            "<article class=card>"
            f"<p class=kicker>{esc(rec.get('label_ar') if ar else rec.get('label_en'))}</p>"
            f"<p>{esc(rec.get('original_ar') if ar else rec.get('original_en'))}</p>"
            f"<p>{esc(rec.get('alternative_ar') if ar else rec.get('alternative_en'))}</p>"
            "<p class=note>" + ("إعادة بناء تحليلية. ليست صورة ثلاثية الأبعاد." if ar else "Analyst reconstruction. Not a 3D rebuild.") + "</p>"
            "</article>"
        )
    script_items = []
    for section in (package.get("script") or {}).get("sections") or []:
        heading = section.get("title_ar") if ar else section.get("title")
        body = section.get("content_ar") if ar else section.get("content")
        script_items.append(f"<li><b>{esc(heading)}:</b> {esc(body)}</li>")
    impacts = []
    for card in package.get("substitution_impacts") or []:
        if card.get("kind") == "no_score_change" and not card.get("clear_case"):
            continue
        incoming = "، ".join(card.get("incoming") or []) if ar else ", ".join(card.get("incoming") or [])
        minute = card.get("minute")
        team = loc_team(card.get("team"), ar=ar)
        score = card.get("score_at_sub") or {}
        impacts.append(
            f"<li>{esc(team)} {esc(minute)}' — {esc(incoming)} "
            f"({'النتيجة' if ar else 'score'} {esc(score.get('home'))}–{esc(score.get('away'))})</li>"
        )
    presenter = package.get("presenter") or {}
    presenter_note = (
        "شخصية المقدم الافتراضي غير مبنية. الحزمة: النص والصوت والشرائح."
        if ar else
        "Virtual presenter character was not built. Package: script, voice, and slides."
    )
    sections = [
        f"<p class=kicker>{esc('حصاد الجولة' if ar else 'Weekly harvest')}</p><h1>{esc(title)}</h1><p>{esc(exec_sum)}</p>",
        "<h2>" + ("نتائج الجولة" if ar else "Round results") + "</h2>" + results_table,
        "<h2>" + ("نجم الجولة" if ar else "Player of the round") + "</h2>" + (player_html or ""),
        "<h2>" + ("قرار المدرب" if ar else "Coach decision") + "</h2><p>" + esc(coach_html) + "</p>",
        ((" <h2>" + ("الاستحواذ بلا فوز" if ar else "Possession without the win") + "</h2>" + mismatch_table) if mismatch_table else ""),
        "<h2>" + ("أثر التبديل على المباراة" if ar else "What changed after the substitution") + "</h2>"
        + ("<ul>" + "".join(impacts) + "</ul>" if impacts else "<p>" + ("لا توجد حالة واضحة على خط الأهداف." if ar else "No clear case on the goal timeline.") + "</p>")
        + "<p class=note>" + ("تسلسل النتيجة بعد التبديل، لا إثبات سببي من الصورة." if ar else "Score timeline after the change, not causal proof from pictures.") + "</p>",
        "<h2>" + ("قراءة الموسم" if ar else "Season note") + "</h2><p>" + esc(season_html) + "</p>",
        "<h2>" + ("إعادة البناء" if ar else "Reconstruction") + "</h2>" + ("".join(recon_html) or "<p>—</p>"),
        "<h2>" + ("الخلاصة" if ar else "Verdict") + "</h2><p>" + esc(verdict) + "</p>",
    ]
    body = "".join(f"<section>{s}</section>" for s in sections)
    return (
        f'<!doctype html><html lang="{lang}" dir="{"rtl" if ar else "ltr"}"><head><meta charset="utf-8">'
        f"<title>{esc(title)}</title><style>{CSS}</style></head><body><main>{body}</main></body></html>"
    )


def render_graphics_html(package: dict) -> str:
    cards = []
    for row in package.get("matches") or []:
        cards.append(
            f"<article class=card><div class=hero><span>{esc(row.get('home_ar'))}</span>"
            f"<strong>{esc(row.get('score'))}</strong><span>{esc(row.get('away_ar'))}</span></div></article>"
        )
    standout = ((package.get("harvest") or {}).get("standout_player") or {})
    player = ""
    if standout:
        player = (
            f"<article class=card><p class=kicker>نجم الجولة</p>"
            f"<h2>{esc(loc_player(standout.get('player'), True))}</h2>"
            f"<p>{esc(loc_team(standout.get('team'), True))}</p>"
            f"<p>{esc(standout.get('goals'))} أهداف</p></article>"
        )
    return (
        f'<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">'
        f"<title>حصاد الجولة — شاشات</title><style>{CSS}</style></head>"
        f"<body><main><h1>شاشات الحصاد</h1><div class=cards>{''.join(cards)}{player}</div>"
        "<p class=note>قوالب رسوم. شخصية المقدم غير مبنية.</p></main></body></html>"
    )


def write_pdf(package: dict, path: Path, lang: str):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.pdfbase.ttfonts import TTFont
    from build_match_report import iter_draw_pieces, shape_rtl_piece

    ar = lang == "ar"
    font = "Helvetica"
    font_bold = "Helvetica-Bold"
    if ar:
        pdfmetrics.registerFont(TTFont("AdaArabicWeekly", "/Library/Fonts/Arial Unicode.ttf"))
        font = font_bold = "AdaArabicWeekly"
    styles = getSampleStyleSheet()
    align = TA_RIGHT if ar else TA_LEFT
    title_style = ParagraphStyle("t", parent=styles["Title"], fontName=font_bold, fontSize=20, leading=26,
                                 textColor=colors.HexColor("#12304c"), alignment=TA_CENTER, spaceAfter=10)
    h_style = ParagraphStyle("h", parent=styles["Heading1"], fontName=font_bold, fontSize=14, leading=18,
                             textColor=colors.HexColor("#1264a3"), alignment=align, spaceBefore=6, spaceAfter=6)
    body = ParagraphStyle("b", parent=styles["BodyText"], fontName=font, fontSize=10.5, leading=15, alignment=align, spaceAfter=6)

    class ArabicLine(Flowable):
        """Same isolation as match reports: Arabic per word, LTR names/scores intact."""

        def __init__(self, text, style, space_after=None):
            super().__init__()
            self.text = str(text)
            self.style = style
            self.space_after = style.spaceAfter if space_after is None else space_after
            self._lines = []
            self._avail = 0
            self._ascent = abs(pdfmetrics.getAscent(style.fontName) * style.fontSize / 1000.0)
            self._descent = abs(pdfmetrics.getDescent(style.fontName) * style.fontSize / 1000.0)
            self._line_h = max(style.leading, self._ascent + self._descent + 2)

        def _width(self, text):
            return stringWidth(text, self.style.fontName, self.style.fontSize)

        def wrap(self, availWidth, availHeight):
            self.width = self._avail = max(float(availWidth), 1.0)
            lines, current, cur_w = [], [], 0
            for kind, chunk in iter_draw_pieces(self.text):
                visual = chunk if kind == "ltr" else shape_rtl_piece(chunk)
                width = self._width(visual)
                if current and cur_w + width > self._avail and chunk.strip():
                    lines.append(current)
                    current, cur_w = [(kind, visual)], width
                else:
                    if not current and not chunk.strip():
                        continue
                    current.append((kind, visual))
                    cur_w += width
            if current:
                lines.append(current)
            self._lines = lines or [[("rtl", "")]]
            self.height = self._line_h * len(self._lines) + max(self.space_after, 2)
            return self.width, self.height

        def draw(self):
            self.canv.setFillColor(self.style.textColor)
            self.canv.setFont(self.style.fontName, self.style.fontSize)
            y = self.height - self.space_after - self._ascent
            for line in self._lines:
                total = sum(self._width(chunk) for _, chunk in line)
                if self.style.alignment == TA_CENTER:
                    x = (self._avail + total) / 2.0
                elif self.style.alignment == TA_LEFT:
                    x = total
                else:
                    x = self._avail
                for kind, chunk in line:
                    width = self._width(chunk)
                    x -= width
                    self.canv.drawString(x, y, chunk)
                y -= self._line_h

    def add(story, text, style):
        if not text:
            return
        if ar:
            story.append(ArabicLine(text, style))
        else:
            story.append(Paragraph(esc(text).replace("\n", "<br/>"), style))

    loc = (package.get("localized") or {}).get("ar") or {}
    title = "حصاد الجولة" if ar else ((package.get("round") or {}).get("label_en") or "Weekly harvest")
    small = ParagraphStyle("s", parent=body, fontSize=8.5, leading=11, spaceAfter=3)
    story = []
    add(story, title or ("حصاد الجولة" if ar else "Weekly harvest"), title_style)
    add(story, package.get("executive_summary_ar") if ar else package.get("executive_summary"), body)
    story.append(Spacer(1, 4 * mm))
    add(story, "نتائج الجولة" if ar else "Round results", h_style)
    headers = ["المباراة", "النتيجة", "الاستراحة", "الإطار"] if ar else ["Match", "Score", "HT", "Setting"]
    data = [[Paragraph(esc(h), small) if not ar else ArabicLine(h, small) for h in headers]]
    for row in package.get("matches") or []:
        home = row.get("home_ar") if ar else row.get("home")
        away = row.get("away_ar") if ar else row.get("away")
        cells = [
            f"{home} — {away}",
            row.get("score") or "",
            row.get("halftime") or "",
            (row.get("setting_ar") if ar else row.get("setting")) or "",
        ]
        data.append([ArabicLine(str(c), small) if ar else Paragraph(esc(c), small) for c in cells])
    if len(data) > 1:
        table = Table(data, colWidths=[50 * mm, 28 * mm, 28 * mm, 64 * mm])
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#d9eaf7")),
            ("GRID", (0, 0), (-1, -1), .5, colors.HexColor("#86a9c3")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(table)
        story.append(Spacer(1, 4 * mm))
    harvest = package.get("harvest") or {}
    add(story, "نجم الجولة" if ar else "Player of the round", h_style)
    standout = harvest.get("standout_player") or {}
    if standout:
        extras = []
        if standout.get("goals"):
            extras.append(f"{standout.get('goals')} {'أهداف' if ar else 'goals'}")
        if standout.get("rating_title"):
            extras.append(f"{'تقييم' if ar else 'rating'} {standout.get('rating_title')}")
        line = f"{loc_player(standout.get('player'), ar=ar)} — {loc_team(standout.get('team'), ar=ar)}"
        if extras:
            line += " · " + " · ".join(str(x) for x in extras)
        add(story, line, body)
    add(story, "قرار المدرب" if ar else "Coach decision", h_style)
    coach = harvest.get("coach_decision") or {}
    add(story, coach.get("copy_ar") if ar else coach.get("copy_en"), body)
    mismatches = harvest.get("possession_mismatches") or []
    if mismatches:
        add(story, "الاستحواذ بلا فوز" if ar else "Possession without the win", h_style)
        mh = ["استحواذ أعلى", "الفائز", "النتيجة"] if ar else ["More of the ball", "Winner", "Score"]
        md = [[ArabicLine(h, small) if ar else Paragraph(esc(h), small) for h in mh]]
        for row in mismatches:
            md.append([
                ArabicLine(loc_team(row.get("possessor"), ar=ar), small) if ar else Paragraph(esc(row.get("possessor") or ""), small),
                ArabicLine(loc_team(row.get("winner"), ar=ar), small) if ar else Paragraph(esc(row.get("winner") or ""), small),
                ArabicLine(str(row.get("score") or ""), small) if ar else Paragraph(esc(row.get("score") or ""), small),
            ])
        mt = Table(md, colWidths=[55 * mm, 55 * mm, 40 * mm])
        mt.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#d9eaf7")),
            ("GRID", (0, 0), (-1, -1), .5, colors.HexColor("#86a9c3")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(mt)
        story.append(Spacer(1, 3 * mm))
    add(story, "قراءة الموسم" if ar else "Season note", h_style)
    season = harvest.get("season_note") or {}
    add(story, season.get("copy_ar") if ar else season.get("copy_en"), body)
    recs = package.get("reconstructions") or []
    if recs:
        add(story, "إعادة البناء" if ar else "Reconstruction", h_style)
        rec = recs[0]
        add(story, rec.get("original_ar") if ar else rec.get("original_en"), body)
        add(story, rec.get("alternative_ar") if ar else rec.get("alternative_en"), body)
    SimpleDocTemplate(
        str(path), pagesize=A4, rightMargin=16 * mm, leftMargin=16 * mm,
        topMargin=14 * mm, bottomMargin=14 * mm, title="Ada2AI Weekly Round",
    ).build(story)


def wrap_text(text, font, max_width):
    words = text.split()
    lines, current = [], ""
    for word in words:
        trial = (current + " " + word).strip()
        if font.getlength(trial) <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [""]


def render_slide(path: Path, kicker: str, title: str, body: str, ar=True):
    from PIL import Image, ImageDraw, ImageFont
    import arabic_reshaper
    from bidi.algorithm import get_display

    img = Image.new("RGB", (1920, 1080), (7, 19, 33))
    draw = ImageDraw.Draw(img)
    font_path = "/Library/Fonts/Arial Unicode.ttf"
    kicker_font = ImageFont.truetype(font_path, 36)
    title_font = ImageFont.truetype(font_path, 64)
    body_font = ImageFont.truetype(font_path, 40)

    def shape(text):
        if not ar:
            return text
        return get_display(arabic_reshaper.reshape(text))

    def draw_block(text, font, y, fill, max_width=1600):
        lines = wrap_text(shape(text), font, max_width)
        for line in lines[:7]:
            w = font.getlength(line)
            x = 1920 - 120 - w if ar else 120
            draw.text((x, y), line, font=font, fill=fill)
            y += int(font.size * 1.35)
        return y

    draw.rectangle((0, 0, 1920, 18), fill=(143, 197, 255))
    y = 80
    y = draw_block(kicker, kicker_font, y, (143, 197, 255))
    y += 20
    y = draw_block(title, title_font, y, (255, 255, 255))
    y += 30
    draw_block(body, body_font, y, (234, 242, 255))
    img.save(path)


async def synth_section(text: str, dest: Path, voice: str):
    import edge_tts
    communicate = edge_tts.Communicate(text, voice=voice, rate="-8%")
    await communicate.save(str(dest))


def probe_duration(path: Path) -> float:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True,
    )
    try:
        return max(float((proc.stdout or "2").strip() or 2), 1.2)
    except ValueError:
        return 2.0


def assemble_video(slides, audios, dest: Path) -> bool:
    work = dest.parent / "ffmpeg-work"
    work.mkdir(parents=True, exist_ok=True)
    parts = []
    for i, (slide, audio) in enumerate(zip(slides, audios)):
        duration = probe_duration(audio) + 0.35
        clip = work / f"clip-{i:02d}.mp4"
        cmd = [
            "ffmpeg", "-y", "-loop", "1", "-i", str(slide), "-i", str(audio),
            "-c:v", "libx264", "-tune", "stillimage", "-c:a", "aac", "-b:a", "192k",
            "-pix_fmt", "yuv420p", "-shortest", "-t", f"{duration:.2f}",
            "-vf", "scale=1920:1080", str(clip),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0 or not clip.exists():
            return False
        parts.append(clip)
    list_file = work / "concat.txt"
    list_file.write_text("".join(f"file '{p}'\n" for p in parts), encoding="utf-8")
    proc = subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file),
         "-c", "copy", str(dest)],
        capture_output=True, text=True,
    )
    return proc.returncode == 0 and dest.exists()


def build_video(package: dict, output: Path) -> dict:
    slides_dir = output / "slides"
    audio_dir = output / "audio"
    slides_dir.mkdir(parents=True, exist_ok=True)
    audio_dir.mkdir(parents=True, exist_ok=True)
    sections = (package.get("script") or {}).get("sections") or []
    slides, audios = [], []
    kicker = "حصاد الجولة"
    for i, section in enumerate(sections):
        slide = slides_dir / f"{i:02d}-{section.get('id')}.png"
        audio = audio_dir / f"{i:02d}-{section.get('id')}.mp3"
        render_slide(slide, kicker, section.get("title_ar") or section.get("title"), section.get("content_ar") or "")
        try:
            asyncio.run(synth_section(section.get("content_ar") or section.get("content") or "", audio, "ar-SA-HamedNeural"))
        except Exception as exc:
            return {"status": "blocked", "reason": f"voice synthesis failed: {exc}", "video": None}
        if not audio.exists() or audio.stat().st_size < 500:
            return {"status": "blocked", "reason": "voice file missing or empty", "video": None}
        slides.append(slide)
        audios.append(audio)
    video = output / "weekly-broadcast.mp4"
    ok = assemble_video(slides, audios, video)
    if not ok:
        return {"status": "blocked", "reason": "ffmpeg assemble failed", "video": None, "slides": [str(s) for s in slides], "audio": [str(a) for a in audios]}
    return {"status": "ok", "video": str(video), "slides": [str(s) for s in slides], "audio": [str(a) for a in audios]}


def load_reports(paths):
    reports, used = [], []
    for path in paths:
        path = Path(path)
        reports.append(json.loads(path.read_text(encoding="utf-8")))
        used.append(str(path))
    return reports, used


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", default=str(ROOT / "reports/weekly-round/analytical-round-2026-08-29"))
    parser.add_argument("--corpus-dir", default=str(DEFAULT_CORPUS_DIR))
    parser.add_argument("--skip-video", action="store_true")
    parser.add_argument("reports", nargs="*")
    args = parser.parse_args()
    paths = [Path(p) for p in args.reports] if args.reports else DEFAULT_MATCHES
    reports, used = load_reports(paths)
    persist = persist_reports(reports, Path(args.corpus_dir), source_paths=used)
    local_matches = persist["records"] or load_corpus(Path(args.corpus_dir))
    package = build_weekly_package(reports, source_paths=used)
    season_engine = SeasonIntelligenceEngine(local_matches=local_matches)
    package["season"].update(season_engine.get_summary())
    package["season"]["local_round"] = season_engine.summarize_local_round()
    graphics = GraphicsDataGenerator().generate_weekly_templates(package)
    package["graphics"] = graphics
    editorial = EditorialEngine().generate_weekly_round_script(package)
    package["editorial_script"] = editorial.to_dict()
    recon_engine = AIReconstructionEngine()
    package["reconstruction_wrapped"] = [
        recon_engine.reconstruct_from_verified_timeline(card)
        for card in package.get("reconstructions") or []
    ]
    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    video_info = {"status": "skipped"}
    if not args.skip_video:
        video_info = build_video(package, output)
    voice = None
    video_path = None
    if video_info.get("audio"):
        voice = video_info["audio"]
    if video_info.get("video"):
        video_path = video_info["video"]
        package["presenter"]["final_broadcast_video"] = video_path
        package["presenter"]["voice_audio"] = voice
    else:
        package["presenter"]["final_broadcast_video"] = "not_built"
        package["presenter"]["voice_audio"] = "not_built" if video_info.get("status") != "ok" else voice
    package["presenter"]["virtual_presenter"] = "not_built"
    package["tv_package"] = build_weekly_tv_package(package, voice_audio=voice or "UNAVAILABLE", video_path=video_path or "UNAVAILABLE")
    (output / "weekly-round.json").write_text(json.dumps(package, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output / "graphics-payload.json").write_text(json.dumps(graphics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    script = package.get("script") or {}
    (output / "presenter-script.json").write_text(json.dumps(script, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ar_lines, en_lines = [], []
    for section in script.get("sections") or []:
        ar_lines.append(f"[{section.get('title_ar')}]\n{section.get('content_ar')}\n")
        en_lines.append(f"[{section.get('title')}]\n{section.get('content')}\n")
    (output / "presenter-script-AR.txt").write_text("\n".join(ar_lines), encoding="utf-8")
    (output / "presenter-script-EN.txt").write_text("\n".join(en_lines), encoding="utf-8")
    (output / "weekly-intelligence-report-AR.html").write_text(render_html(package, "ar"), encoding="utf-8")
    (output / "weekly-intelligence-report-EN.html").write_text(render_html(package, "en"), encoding="utf-8")
    (output / "graphics-templates.html").write_text(render_graphics_html(package), encoding="utf-8")
    write_pdf(package, output / "weekly-intelligence-report-AR.pdf", "ar")
    write_pdf(package, output / "weekly-intelligence-report-EN.pdf", "en")
    manifest = {
        "output_dir": str(output),
        "corpus_dir": str(args.corpus_dir),
        "match_count": len(reports),
        "video": video_info,
        "files": sorted(str(p) for p in output.rglob("*") if p.is_file()),
    }
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": "success",
        "output_dir": str(output),
        "match_count": len(reports),
        "video_status": video_info.get("status"),
        "video": video_info.get("video"),
        "gist_ar": (package.get("harvest") or {}).get("gist_ar"),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
