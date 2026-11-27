"""ATS-safe, single-column, text-selectable exports: Markdown, PDF (reportlab), DOCX."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from .truthfulness import GroundingReport


def render_markdown(json_resume: dict[str, Any]) -> str:
    basics = json_resume.get("basics") or {}
    lines: list[str] = [f"# {basics.get('name', 'Your Name')}"]
    if basics.get("label"):
        lines.append(f"**{basics['label']}**")
    contact = " | ".join(filter(None, [
        basics.get("email", ""),
        str((basics.get("location") or {}).get("city", "")),
        next((str(p.get("url")) for p in basics.get("profiles") or [] if p.get("url")), ""),
    ]))
    if contact:
        lines.append(contact)
    lines.append("")
    if basics.get("summary"):
        lines += ["## Summary", basics["summary"], ""]
    if json_resume.get("work"):
        lines.append("## Experience")
        for job in json_resume["work"]:
            dates = f"{job.get('startDate', '')} - {job.get('endDate') or 'Present'}"
            lines.append(f"### {job.get('position', '')} - {job.get('name', '')}")
            lines.append(f"*{dates}*" + (f" | {job['location']}" if job.get("location") else ""))
            if job.get("summary"):
                lines.append(job["summary"])
            for highlight in job.get("highlights") or []:
                lines.append(f"- {highlight}")
            lines.append("")
    if json_resume.get("projects"):
        lines.append("## Projects")
        for project in json_resume["projects"]:
            lines.append(f"### {project.get('name', '')}")
            if project.get("description"):
                lines.append(project["description"])
            for highlight in project.get("highlights") or []:
                lines.append(f"- {highlight}")
            lines.append("")
    if json_resume.get("education"):
        lines.append("## Education")
        for edu in json_resume["education"]:
            parts = [p for p in [edu.get("studyType", ""), edu.get("area", ""),
                                 edu.get("institution", "")] if p]
            lines.append(f"- {' '.join(parts)}" + (
                f" ({edu.get('endDate')})" if edu.get("endDate") else ""))
        lines.append("")
    if json_resume.get("skills"):
        lines.append("## Skills")
        names = [str(s.get("name", "")) for s in json_resume["skills"] if s.get("name")]
        lines.append(", ".join(names))
        lines.append("")
    if json_resume.get("certificates"):
        lines.append("## Certifications")
        for cert in json_resume["certificates"]:
            lines.append(f"- {cert.get('name', '')}" + (
                f" ({cert.get('date')})" if cert.get("date") else ""))
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def write_pdf(text: str, path: Path, title: str = "Résumé") -> Path:
    """Single-column, selectable-text PDF with no tables, columns or icons."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    path.parent.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()
    body = ParagraphStyle("Body", parent=styles["BodyText"], fontSize=10, leading=14)
    heading = ParagraphStyle("Heading", parent=styles["Heading2"], fontSize=12, leading=16,
                             spaceBefore=8, spaceAfter=4)
    name_style = ParagraphStyle("Name", parent=styles["Title"], fontSize=18, leading=22)
    doc = SimpleDocTemplate(str(path), pagesize=A4, title=title,
                            leftMargin=20 * mm, rightMargin=20 * mm,
                            topMargin=18 * mm, bottomMargin=18 * mm)
    flow = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            flow.append(Spacer(1, 4))
            continue
        if line.startswith("# "):
            flow.append(Paragraph(_escape(line[2:]), name_style))
        elif line.startswith("## "):
            flow.append(Paragraph(_escape(line[3:]), heading))
        elif line.startswith("### "):
            flow.append(Paragraph(f"<b>{_escape(line[4:])}</b>", body))
        elif line.startswith("- "):
            flow.append(Paragraph(f"&bull; {_escape(line[2:])}", body))
        else:
            flow.append(Paragraph(_escape(line.replace("**", "")), body))
    doc.build(flow)
    return path


def _escape(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def write_docx(text: str, path: Path) -> Path:
    from docx import Document
    from docx.shared import Pt

    path.parent.mkdir(parents=True, exist_ok=True)
    document = Document()
    style = document.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10.5)
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("# "):
            document.add_heading(line[2:], level=0)
        elif line.startswith("## "):
            document.add_heading(line[3:], level=1)
        elif line.startswith("### "):
            document.add_heading(line[4:], level=2)
        elif line.startswith("- "):
            document.add_paragraph(line[2:], style="List Bullet")
        else:
            document.add_paragraph(line.replace("**", ""))
    document.save(str(path))
    return path


def export_resume(json_resume: dict[str, Any], out_dir: Path, stem: str = "resume",
                  formats: tuple[str, ...] = ("pdf", "docx", "md"),
                  report: GroundingReport | None = None) -> dict[str, str]:
    """Write the requested formats and return a path map."""
    out_dir.mkdir(parents=True, exist_ok=True)
    text = render_markdown(json_resume)
    if report is not None and not report.ok:
        text += ("\n## Grounding notes\n" + "\n".join(
            f"- FLAGGED: {violation}" for violation in report.violations[:10]) + "\n")
    stamp = date.today().isoformat()
    written: dict[str, str] = {}
    for fmt in formats:
        target = out_dir / f"{stem}-{stamp}.{fmt}"
        if fmt == "md":
            target.write_text(text, encoding="utf-8")
        elif fmt == "pdf":
            write_pdf(text, target)
        elif fmt == "docx":
            write_docx(text, target)
        else:
            continue
        written[fmt] = str(target)
    return written
