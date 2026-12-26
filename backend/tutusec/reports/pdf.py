"""Assessment report as PDF. Everything printed comes from stored results."""
import io
from collections import Counter
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    CondPageBreak,
    Flowable,
    Frame,
    KeepTogether,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from .. import models as m
from ..engines.base import SEVERITIES
from ..engines.registry import CATEGORIES, ENGINES

FONTS = Path(__file__).parent / "fonts"
for name, file in (("HG", "Hanken-Regular"), ("HGB", "Hanken-Bold"), ("Mono", "Mono-Regular")):
    pdfmetrics.registerFont(TTFont(name, FONTS / f"{file}.ttf"))
pdfmetrics.registerFontFamily("HG", normal="HG", bold="HGB", italic="HG", boldItalic="HGB")

INK, SOFT, LINE, WASH = (colors.HexColor(c) for c in ("#1A1718", "#6B6468", "#E3DDDF", "#F7F4F4"))
NIGHT, CREAM, ROSE, MUTED = (colors.HexColor(c) for c in ("#0A0909", "#F5F2F2", "#CFA1A7", "#A6A0A5"))
SEV = {k: colors.HexColor(v) for k, v in {"critical": "#E43633", "high": "#E58B45", "medium": "#D8B45C", "low": "#6C9F82", "informational": "#A6A0A5"}.items()}
STATUS = {"open": "Open", "in_progress": "In progress", "fixed": "Fixed", "accepted_risk": "Accepted risk", "false_positive": "False positive"}
CLASS = {"confirmed": "Confirmed", "potential": "Potential", "informational": "Observation", "unverified": "Unverified"}
RUN = {"completed": "Completed", "failed": "Did not finish", "unavailable": "Not available", "skipped": "Not applicable", "cancelled": "Cancelled", "pending": "Not run", "running": "Not finished"}
W, H = A4
MARGIN = 20 * mm
BODY = W - 2 * MARGIN


def st(name, **kw):
    base = dict(fontName="HG", fontSize=9.5, leading=14, textColor=INK)
    return ParagraphStyle(name, **(base | kw))


P = st("p", spaceAfter=5)
SMALL = st("small", fontSize=8.2, leading=11.5, textColor=SOFT)
CELL = st("cell", fontSize=8.6, leading=12)
CELL_R = st("cellr", fontSize=8.6, leading=12, alignment=TA_RIGHT)
HEAD = st("head", fontName="HGB", fontSize=8.2, leading=11, textColor=SOFT)
H1 = st("h1", fontName="HGB", fontSize=17, leading=22, spaceBefore=16, spaceAfter=8)
H2 = st("h2", fontName="HGB", fontSize=11.5, leading=15.5, spaceAfter=3)
LABEL = st("label", fontName="HGB", fontSize=8.6, leading=12, spaceBefore=6, spaceAfter=1, keepWithNext=1)
MONO = st("mono", fontName="Mono", fontSize=7.3, leading=10.4)


def t(value) -> str:
    """Escape untrusted text and drop characters XML cannot carry."""
    text = "".join(c for c in str(value if value is not None else "") if c in "\n\t" or ord(c) >= 32)
    return escape(text).replace("\n", "<br/>")


def para(value, style=P):
    return Paragraph(t(value), style)


def wrap_mono(text: str, width: int = 100) -> str:
    out = []
    for line in text.expandtabs(2).splitlines()[:28]:
        while len(line) > width:
            out.append(line[:width])
            line = "  " + line[width:]
        out.append(line)
    if len(out) > 28:
        out = [*out[:27], "… shortened"]
    return "<br/>".join(escape("".join(c for c in x if ord(c) >= 32)).replace(" ", "&nbsp;") for x in out)


def table(rows, widths, head=True, extra=()):
    tb = Table(rows, colWidths=widths, repeatRows=1 if head else 0)
    tb.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.5, LINE), ("LEFTPADDING", (0, 0), (0, -1), 0),
                            ("RIGHTPADDING", (-1, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5), *extra]))
    return tb


class SeverityBar(Flowable):
    """One bar split by severity, with a labelled key so colour is never the only cue."""

    def __init__(self, counts):
        super().__init__()
        self.counts, self.width, self.height = counts, BODY, 48

    def draw(self):
        c, total, x = self.canv, sum(self.counts.values()), 0
        shown = [s for s in SEVERITIES if self.counts.get(s)]
        avail = self.width - 2 * max(len(shown) - 1, 0)
        for s in shown:
            w = avail * self.counts[s] / total
            c.setFillColor(SEV[s])
            c.roundRect(x, 34, w, 10, min(2, w / 2), stroke=0, fill=1)
            x += w + 2
        if not total:
            c.setFillColor(LINE)
            c.roundRect(0, 34, self.width, 10, 2, stroke=0, fill=1)
        step = self.width / 5
        for i, s in enumerate(SEVERITIES):
            c.setFillColor(SEV[s])
            c.roundRect(i * step, 7, 7, 7, 1.5, stroke=0, fill=1)
            c.setFillColor(INK)
            c.setFont("HGB", 11)
            c.drawString(i * step + 12, 6.5, str(self.counts.get(s, 0)))
            c.setFont("HG", 8.5)
            c.setFillColor(SOFT)
            c.drawString(i * step + 14 + pdfmetrics.stringWidth(str(self.counts.get(s, 0)), "HGB", 11) + 2, 7, s.capitalize())


def mark(c, x, y, s, color):
    """TutuSec QA mark: a shield outline with a check stroke, drawn on a 24-unit grid."""
    k = s / 24
    c.saveState()
    c.translate(x, y)
    c.scale(k, k)
    c.setStrokeColor(color)
    c.setLineWidth(1.9)
    c.setLineJoin(1)
    c.setLineCap(1)
    p = c.beginPath()
    p.moveTo(12, 22)
    p.lineTo(20.5, 18.6)
    p.lineTo(20.5, 11.5)
    p.curveTo(20.5, 6.6, 16.8, 3.2, 12, 1.8)
    p.curveTo(7.2, 3.2, 3.5, 6.6, 3.5, 11.5)
    p.lineTo(3.5, 18.6)
    p.close()
    c.drawPath(p)
    p = c.beginPath()
    p.moveTo(8, 12)
    p.lineTo(11, 9)
    p.lineTo(16.2, 14.8)
    c.drawPath(p)
    c.restoreState()


def overall(counts: Counter, a: m.Assessment) -> str:
    ran = sum(r.status == "completed" for r in a.runs)
    scope = "within the scope of the tests performed"
    if not any(ENGINES[r.engine].categories - {"functional", "accessibility"} for r in a.runs if r.status == "completed" and r.engine in ENGINES):
        return "No security test completed in this assessment, so this report makes no statement about security. See the quality results and testing limitations."
    if counts["critical"]:
        lead = f"{counts['critical']} critical finding(s) were detected {scope}. Resolve these before deployment."
    elif counts["high"]:
        lead = f"No critical vulnerabilities detected {scope}. {counts['high']} high-severity finding(s) need attention before deployment."
    elif sum(counts[s] for s in ("medium", "low")):
        lead = f"No critical or high-severity vulnerabilities detected {scope}. Lower-severity findings remain."
    else:
        lead = f"No critical, high, medium or low-severity vulnerabilities detected {scope}."
    gaps = len(a.runs) - ran
    return lead + (f" {gaps} planned test(s) did not run or did not finish, so coverage is incomplete." if gaps else "")


def build_report(a: m.Assessment) -> bytes:
    app, det = a.application, (a.artifact.detection if a.artifact else {})
    found = sorted(((o, o.finding) for o in a.occurrences if o.result == "detected"), key=lambda x: (SEVERITIES.index(x[1].severity), x[1].title))
    fixed = [o.finding for o in a.occurrences if o.result == "not_detected"]
    counts = Counter(f.severity for _, f in found)
    done = [r for r in a.runs if r.status == "completed"]
    not_done = [r for r in a.runs if r.status != "completed"]
    date = f"{a.finished_at or a.created_at:%d %B %Y, %H:%M} UTC"
    buf = io.BytesIO()

    def cover(c, _):
        c.setFillColor(NIGHT)
        c.rect(0, 0, W, H, stroke=0, fill=1)
        mark(c, MARGIN, H - 34 * mm, 26, ROSE)
        c.setFillColor(CREAM)
        c.setFont("HGB", 13)
        c.drawString(MARGIN + 34, H - 31.4 * mm, "TutuSec QA")
        y = H - 112 * mm
        title = Paragraph(t(app.name), st("ct", fontName="HGB", fontSize=34, leading=39, textColor=CREAM))
        _, h = title.wrap(BODY, 200)
        title.drawOn(c, MARGIN, y)
        c.setFont("HG", 13)
        c.setFillColor(ROSE)
        c.drawString(MARGIN, y + h + 9 * mm, "Application assessment report")
        lead = Paragraph(t(overall(counts, a)), st("cl", fontSize=11.5, leading=17, textColor=MUTED))
        _, h2 = lead.wrap(BODY * 0.8, 200)
        lead.drawOn(c, MARGIN, y - h2 - 8 * mm)
        x = MARGIN
        for s in SEVERITIES:
            c.setFillColor(SEV[s])
            c.rect(x, 62 * mm, BODY / 5 - 6, 1.6, stroke=0, fill=1)
            c.setFillColor(CREAM)
            c.setFont("HGB", 24)
            c.drawString(x, 50 * mm, str(counts[s]))
            c.setFont("HG", 9)
            c.setFillColor(MUTED)
            c.drawString(x, 44.5 * mm, s.capitalize())
            x += BODY / 5
        c.setFont("HG", 9)
        c.drawString(MARGIN, 22 * mm, date)
        c.drawRightString(W - MARGIN, 22 * mm, f"Assessment {a.id[:8]}")

    def page(c, doc):
        c.setFont("HG", 8)
        c.setFillColor(SOFT)
        c.drawString(MARGIN, H - 13 * mm, f"TutuSec QA · {app.name[:70]}")
        c.drawRightString(W - MARGIN, 11 * mm, str(doc.page))
        c.drawString(MARGIN, 11 * mm, "Automated assessment. It does not replace a manual penetration test.")

    doc = BaseDocTemplate(buf, pagesize=A4, title=f"{app.name} assessment report", author="TutuSec QA", subject="Application assessment report")
    frame = Frame(MARGIN, 18 * mm, BODY, H - 38 * mm, 0, 0, 0, 0)
    doc.addPageTemplates([PageTemplate("cover", [Frame(0, 0, W, H)], onPage=cover), PageTemplate("body", [frame], onPage=page)])
    s: list = [NextPageTemplate("body"), PageBreak()]

    def h1(text, need=40 * mm):
        s.extend([CondPageBreak(need), Paragraph(text, H1)])

    h1("Application details")
    facts = [("Application", app.name), ("Assessment date", date), ("Type", det.get("type") or "Live website"),
             ("Technology", ", ".join(det.get("technologies") or []) or "Not identified"), ("Languages", ", ".join(det.get("languages") or {}) or "Not identified")]
    if a.artifact:
        facts += [("File tested", f"{a.artifact.filename} ({a.artifact.size / 1e6:.2f} MB)"), ("SHA-256", a.artifact.sha256)]
    if a.config.get("test_against") == "target" or not a.artifact or any(r.engine == "schemathesis" and r.status == "completed" for r in a.runs):
        facts.append(("Live address", app.target_url or "Removed since the assessment"))
    s.append(table([[para(k, HEAD), para(v, CELL)] for k, v in facts], [38 * mm, BODY - 38 * mm], False))

    h1("Summary")
    s.append(para(overall(counts, a)))
    if a.ai_summary:
        s += [para("AI analyst summary", LABEL), para(a.ai_summary["overview"])]
        s += [para("• " + r["text"]) for r in a.ai_summary["key_risks"]]
        s.append(para(f"Written by {a.ai_summary['model']} from the scanner results in this report. Check it against the findings below.", SMALL))
    s += [Spacer(1, 6), SeverityBar(counts), Spacer(1, 4)]
    by_class = Counter(f.classification for _, f in found)
    s.append(para("How sure the tools are: " + ", ".join(f"{by_class[k]} {v.lower()}" for k, v in CLASS.items() if by_class[k]) + "." if found else "No security findings were recorded.", SMALL))

    h1("Tests performed")
    rows = [[para(x, HEAD) for x in ("Tool", "Covers", "Result")]]
    for r in done:
        rows.append([para(f"{ENGINES[r.engine].name} {r.version or ''}", CELL), para(", ".join(CATEGORIES[c] for c in r.categories), CELL),
                     para(f"Completed. {r.reason or ''}", CELL)])
    s.append(table(rows, [50 * mm, 45 * mm, BODY - 95 * mm]) if done else para("No test completed."))
    h1("Tests not performed", 30 * mm)
    rows = [[para(x, HEAD) for x in ("Test", "Reason")]]
    rows += [[para(ENGINES[r.engine].name if r.engine in ENGINES else r.engine, CELL), para(f"{RUN[r.status]}. {r.reason or ''}", CELL)] for r in not_done]
    rows += [[para(label, CELL), para("Not selected for this assessment", CELL)] for c, label in CATEGORIES.items() if c not in a.categories]
    rows.append([para("Manual penetration test", CELL), para("Outside the scope of automated testing", CELL)])
    s.append(table(rows, [55 * mm, BODY - 55 * mm]))

    h1("Findings", 60 * mm)
    if not found:
        s.append(para("No findings were detected within the scope of the tests performed."))
    main = [(o, f) for o, f in found if f.severity != "informational"]
    for i, (o, f) in enumerate(main, 1):
        s += finding_block(i, o, f)
    info = [f for _, f in found if f.severity == "informational"]
    if info:
        h1("Observations", 30 * mm)
        s.append(para("Items worth knowing that are not vulnerabilities on their own.", SMALL))
        s.append(table([[para(x, HEAD) for x in ("Observation", "Location", "Tool")]] + [[para(f.title, CELL), para((f.location or "")[:120], CELL), para(ENGINES[f.engine].name, CELL)] for f in info], [BODY * 0.52, BODY * 0.32, BODY * 0.16]))

    if a.qa_results:
        h1("Quality and accessibility results")
        tally = Counter(q.status for q in a.qa_results)
        s.append(para(f"{tally['passed']} passed, {tally['failed']} failed, {tally['warning']} warnings, {tally['skipped']} not judged."))
        rows = [[para(x, HEAD) for x in ("Check", "Page", "Result")]]
        for q in sorted(a.qa_results, key=lambda q: ("failed", "warning", "skipped", "passed").index(q.status)):
            if q.status in ("failed", "warning"):
                rows.append([Paragraph(f"<b>{t(q.name)}</b><br/>{t(q.detail[:350])}", CELL), para((q.url or "")[:80], CELL), para(q.status.capitalize(), CELL)])
        if len(rows) > 1:
            s.append(table(rows, [BODY * 0.62, BODY * 0.23, BODY * 0.15]))

    h1("Retest results", 30 * mm)
    if fixed or any(f.status in ("open", "in_progress") and len(f.occurrences) > 1 for _, f in found):
        rows = [[para(x, HEAD) for x in ("Finding", "Severity", "Result")]]
        rows += [[para(f.title, CELL), para(f.severity.capitalize(), CELL), para("No longer detected", CELL)] for f in fixed]
        rows += [[para(f.title, CELL), para(f.severity.capitalize(), CELL), para("Still detected", CELL)] for _, f in found if len([o for o in f.occurrences if o.assessment.created_at < a.created_at])]
        s.append(table(rows, [BODY * 0.62, BODY * 0.14, BODY * 0.24]))
        s.append(para("“No longer detected” means the same check ran again and did not find the issue.", SMALL))
    else:
        s.append(para("This assessment has no earlier results to compare with."))

    h1("Testing limitations", 60 * mm)
    for line in [
        "This automated assessment does not replace a comprehensive manual penetration test. Automated tools miss flaws in business logic, access rules and multi-step attacks.",
        "Results apply only to the file and address tested, at the time of testing. Later changes are not covered.",
        "A result with no findings means that the tools listed above did not detect an issue. It does not mean the application is free of vulnerabilities.",
        "Findings marked potential or unverified need review by a person. Some may be false positives.",
        "Impact statements marked as general describe the type of weakness and were not measured in this application.",
        *[f"{ENGINES[r.engine].name}: {r.reason}" for r in done if r.reason],
    ]:
        s.append(para("• " + line))
    doc.build(s)
    return buf.getvalue()


def finding_block(i: int, o: m.Occurrence, f: m.Finding) -> list:
    sev = f"{f.severity.capitalize()} severity · {CLASS[f.classification]} · {f.confidence.capitalize()} confidence · {STATUS[f.status]}"
    where = f"{f.location or f.component or ''}{f', line {o.line}' if o.line else ''}"
    head = Table([["", [Paragraph(f"{i}. {t(f.title)}", H2), para(sev, SMALL), para(where, SMALL)]]], colWidths=[9, BODY - 9])
    head.setStyle(TableStyle([("LINEBEFORE", (0, 0), (0, -1), 3, SEV[f.severity]), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 1), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    ev = Table([[Paragraph(wrap_mono(o.evidence or f.evidence or "No evidence text was provided by the tool."), MONO)]], colWidths=[BODY])
    ev.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), WASH), ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    ai = f.ai_analysis
    out = [Spacer(1, 12), KeepTogether([head, Spacer(1, 4), para(f.description[:900] + ("…" if len(f.description) > 900 else ""))]), para("Evidence", LABEL), ev]
    out += [para("Technical impact" + ("" if ai else " (general)"), LABEL), para(ai["technical_risk"] if ai else f.impact)]
    out += [para("Business impact" + ("" if ai else " (general)"), LABEL), para(ai["business_impact"] if ai else f.business_impact)]
    out += [para("Recommended fix", LABEL), para(f.remediation)]
    if ai:
        out += [para(f"{n}. {x}") for n, x in enumerate(ai["remediation_steps"], 1)]
        out.append(para(f"Impact and steps written by {ai['model']} from the evidence above. {ai['uncertainty']}", SMALL))
    out.append(para(f"Detected by {ENGINES[f.engine].name} on {f.detected_at:%d %B %Y}, rule {f.rule_id}." + (f" Reference: {f.references[0]}" if f.references else ""), SMALL))
    return out
