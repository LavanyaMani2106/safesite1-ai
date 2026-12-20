"""
Step 4A patch for the SafeSite.AI backend (app.py): real PDF safety reports.

What it adds:
  GET /api/v1/reports/<report id>/pdf             opens the report as a PDF in the browser
  GET /api/v1/reports/<report id>/pdf?download=1  downloads it as a file

The PDF is built from the report that "Generate" already saves (site score, workers audited,
violations, resolved, critical incidents, top infractions) and also explains how the score is
calculated. It needs the reportlab package:
    python -m pip install reportlab
If reportlab is missing, the rest of the backend still works and this address explains what to install.

How to run (backend stopped, script saved in the same folder as app.py):
    python patch_step4a.py

A backup is saved as app.py.before_step4.bak. If your app.py does not match, nothing is changed.
"""
import codecs
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
APP_PATH = os.path.join(HERE, "app.py")
BACKUP_PATH = os.path.join(HERE, "app.py.before_step4.bak")

ANCHOR = '@app.route("/health", methods=["GET"])'

NEW_CODE = '''def build_report_pdf(row):
    """Build the PDF for one stored report row and return it as bytes (needs reportlab)."""
    import io
    from xml.sax.saxutils import escape
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    (report_id, generated_at, site_name, date_range, workers, total, resolved,
     score, critical, top_json) = row
    top = json.loads(top_json) if top_json else []
    score = score if score is not None else 0.0
    open_count = max((total or 0) - (resolved or 0), 0)

    navy = colors.HexColor("#1e3a8a")
    light = colors.HexColor("#eef1fa")
    line = colors.HexColor("#c5cbe0")
    if score >= 80:
        score_hex = "#15803d"
    elif score >= 50:
        score_hex = "#b45309"
    else:
        score_hex = "#b91c1c"

    base = getSampleStyleSheet()["Normal"]
    title_style = ParagraphStyle("title", parent=base, fontName="Helvetica-Bold", fontSize=20, leading=24, textColor=navy)
    site_style = ParagraphStyle("site", parent=base, fontName="Helvetica-Bold", fontSize=14, leading=18, spaceBefore=4)
    small_style = ParagraphStyle("small", parent=base, fontSize=9, leading=12, textColor=colors.HexColor("#555555"))
    label_style = ParagraphStyle("label", parent=base, fontName="Helvetica-Bold", fontSize=9, leading=12, textColor=colors.HexColor("#555555"))
    heading_style = ParagraphStyle("heading", parent=base, fontName="Helvetica-Bold", fontSize=12, leading=16, textColor=navy, spaceBefore=10, spaceAfter=4)
    body_style = ParagraphStyle("body", parent=base, fontSize=9.5, leading=14)
    cell_style = ParagraphStyle("cell", parent=base, fontSize=10, leading=13)
    score_style = ParagraphStyle("score", parent=base, fontName="Helvetica-Bold", fontSize=30, leading=34,
                                 textColor=colors.HexColor(score_hex), alignment=2)

    story = [
        Paragraph("Construction Safety Audit Report", title_style),
        Paragraph(escape(str(site_name)), site_style),
        Paragraph("Report ID %s  |  Generated %s  |  Audit period: %s" % (
            escape(str(report_id)), escape(str(generated_at)), escape(str(date_range))), small_style),
        Spacer(1, 8 * mm),
    ]

    score_box = Table(
        [[Paragraph("SITE SAFETY COMPLIANCE SCORE", label_style),
          Paragraph("%.1f%%" % score, score_style)]],
        colWidths=[95 * mm, 75 * mm], rowHeights=[20 * mm])
    score_box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), light),
        ("BOX", (0, 0), (-1, -1), 0.8, line),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("ALIGN", (1, 0), (1, 0), "RIGHT"),
        ("RIGHTPADDING", (1, 0), (1, 0), 14),
    ]))
    story += [score_box, Spacer(1, 6 * mm), Paragraph("Summary", heading_style)]

    summary_rows = [
        ["Workers audited", str(workers)],
        ["Total violations flagged", str(total)],
        ["Resolved infractions", str(resolved)],
        ["Still open", str(open_count)],
        ["Critical incidents (restricted zone)", str(critical)],
    ]
    summary = Table([[Paragraph(a, cell_style), Paragraph("<b>%s</b>" % b, cell_style)] for a, b in summary_rows],
                    colWidths=[120 * mm, 50 * mm])
    summary.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, line),
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, light]),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story += [summary, Paragraph("Top safety infractions", heading_style)]

    header = [Paragraph('<font color="white"><b>Infraction category</b></font>', cell_style),
              Paragraph('<font color="white"><b>Occurrences</b></font>', cell_style)]
    if top:
        data_rows = [[Paragraph(escape(str(item.get("type", ""))), cell_style),
                      Paragraph(str(item.get("count", 0)), cell_style)] for item in top]
    else:
        data_rows = [[Paragraph("No violations recorded", cell_style), Paragraph("0", cell_style)]]
    infractions = Table([header] + data_rows, colWidths=[120 * mm, 50 * mm])
    infractions.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), navy),
        ("GRID", (0, 0), (-1, -1), 0.5, line),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, light]),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story += [infractions, Paragraph("How these numbers are produced", heading_style)]

    story.append(Paragraph(
        "A camera frame is checked by an AI model (YOLOv8) that finds people, helmets and safety vests. "
        "A violation is logged when a person has no helmet, no vest, or stands inside the restricted zone. "
        "The same violation for the same worker is not logged again for %d minutes. "
        "<b>Site safety score = 100 - (violations / workers audited x 15)</b>, and never goes below 0. "
        "Worker IDs are assigned by detection order in the frame; they are not face or identity recognition."
        % (WEBCAM_COOLDOWN_SECONDS // 60), body_style))

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.grey)
        canvas.drawString(20 * mm, 10 * mm, "SafeSite.AI - automated safety audit")
        canvas.drawRightString(A4[0] - 20 * mm, 10 * mm, "Page %d" % doc.page)
        canvas.restoreState()

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
                            topMargin=18 * mm, bottomMargin=18 * mm,
                            title="Safety Audit Report " + str(report_id), author="SafeSite.AI")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


@app.route("/api/v1/reports/<report_id>/pdf", methods=["GET"])
def download_report_pdf(report_id):
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("""
        SELECT id, generated_at, site_name, date_range, total_workers_audited,
               total_violations, resolved_violations, site_safety_score,
               critical_incidents, top_violations
        FROM reports WHERE id = ?
    """, (report_id,)).fetchone()
    conn.close()

    if row is None:
        return jsonify({"error": "Report %s not found." % report_id}), 404

    try:
        pdf_bytes = build_report_pdf(row)
    except ImportError:
        return jsonify({"error": "PDF support is not installed. Run: python -m pip install reportlab"}), 501

    disposition = "attachment" if request.args.get("download") == "1" else "inline"
    return Response(pdf_bytes, mimetype="application/pdf",
                    headers={"Content-Disposition": '%s; filename="%s.pdf"' % (disposition, report_id)})


@app.route("/health", methods=["GET"])'''


def main():
    if not os.path.exists(APP_PATH):
        sys.exit("Could not find app.py next to this script. Save patch_step4a.py in the "
                 "safesite-ai folder and run it again.")

    raw = open(APP_PATH, "rb").read()
    if raw.startswith(codecs.BOM_UTF8):
        encoding = "utf-8-sig"
    else:
        try:
            raw.decode("utf-8")
            encoding = "utf-8"
        except UnicodeDecodeError:
            encoding = "cp1252"
    text = raw.decode(encoding)
    uses_crlf = "\r\n" in text
    text = text.replace("\r\n", "\n")

    if "def build_report_pdf" in text:
        print("app.py already has this patch. Nothing to do.")
        return

    problems = []
    if text.count(ANCHOR) != 1:
        problems.append("  - health route: expected 1 match, found %d" % text.count(ANCHOR))
    for needed in ("import json", "WEBCAM_COOLDOWN_SECONDS",
                   "from flask import Flask, request, jsonify, send_from_directory, Response"):
        if needed not in text:
            problems.append("  - expected to find '%s' in app.py (is the step 3A patch applied?)" % needed)
    if problems:
        print("No changes were made. These checks failed on your app.py:")
        print("\n".join(problems))
        print("Send me this output and I will adjust the patch.")
        sys.exit(1)

    text = text.replace(ANCHOR, NEW_CODE)
    print("  applied: PDF report builder and /api/v1/reports/<id>/pdf")

    try:
        compile(text, "app.py", "exec")
    except SyntaxError as err:
        print("The patched file would not be valid Python (%s). No changes were made." % err)
        sys.exit(1)

    shutil.copy2(APP_PATH, BACKUP_PATH)
    out = text.replace("\n", "\r\n") if uses_crlf else text
    with open(APP_PATH, "wb") as f:
        f.write(out.encode(encoding))

    print("")
    print("Done. Backup saved as app.py.before_step4.bak")
    print("If you have not yet:  python -m pip install reportlab")
    print("Then restart the backend:  python app.py")


if __name__ == "__main__":
    main()
