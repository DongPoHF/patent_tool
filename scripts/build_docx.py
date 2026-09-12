#!/usr/bin/env python
"""build_docx.py - Convert the novelty-search Markdown report to a .docx Word report.

Usage:
    python build_docx.py report.md output.docx

Requires: python-docx (pip install python-docx)
Supports: # / ## / ### / #### headings, paragraphs, bullet & numbered lists,
          Markdown tables, **bold** inline, cover info block (first list after H1).
"""
import re
import sys

try:
    from docx import Document
    from docx.shared import Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
except ImportError:
    sys.stderr.write(
        "python-docx is required. Install with:\n"
        "  python -m pip install python-docx\n"
    )
    sys.exit(1)


def set_cn_font(run, font_cn="宋体", font_en="Times New Roman", size=12, bold=False):
    run.font.name = font_en
    run.font.size = Pt(size)
    run.font.bold = bold
    r = run._element
    rPr = r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.append(rFonts)
    rFonts.set(qn("w:eastAsia"), font_cn)


def add_rich_text(paragraph, text, font_cn="宋体", size=12):
    """Add text with **bold** segments."""
    for i, seg in enumerate(re.split(r"(\*\*[^*]+\*\*)", text)):
        if not seg:
            continue
        if seg.startswith("**") and seg.endswith("**"):
            run = paragraph.add_run(seg[2:-2])
            set_cn_font(run, font_cn=font_cn, size=size, bold=True)
        else:
            run = paragraph.add_run(seg)
            set_cn_font(run, font_cn=font_cn, size=size)


def set_cell_border(cell):
    tcPr = cell._tc.get_or_add_tcPr()
    borders = OxmlElement("w:tcBorders")
    for edge in ("top", "left", "bottom", "right"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        borders.append(el)
    tcPr.append(borders)


def parse_table(lines, i):
    """Parse a Markdown table starting at lines[i] (header row). Return (rows, next_i)."""
    rows = []
    while i < len(lines) and lines[i].strip().startswith("|"):
        cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
        if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
            rows.append(cells)
        i += 1
    return rows, i


def add_table(doc, rows):
    if not rows:
        return
    ncols = max(len(r) for r in rows)
    table = doc.add_table(rows=len(rows), cols=ncols)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for r, row in enumerate(rows):
        for c in range(ncols):
            text = row[c] if c < len(row) else ""
            cell = table.rows[r].cells[c]
            cell.text = ""
            p = cell.paragraphs[0]
            add_rich_text(p, text, size=10.5)
            set_cell_border(cell)
            if r == 0:
                for run in p.runs:
                    run.font.bold = True
    doc.add_paragraph()


def build(md_path, docx_path):
    with open(md_path, "r", encoding="utf-8") as f:
        lines = f.read().splitlines()

    doc = Document()
    # default style
    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(12)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

    i, n = 0, len(lines)
    in_cover = False
    cover_done = False

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # headings
        m = re.match(r"^(#{1,4})\s+(.*)", stripped)
        if m:
            level = len(m.group(1))
            text = m.group(2).strip()
            if level == 1:
                p = doc.add_heading("", level=0)
                add_rich_text(p, text, font_cn="黑体", size=16)
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                in_cover = True
            elif level == 2:
                in_cover = False
                cover_done = True
                p = doc.add_heading("", level=1)
                add_rich_text(p, text, font_cn="黑体", size=14)
            elif level == 3:
                p = doc.add_heading("", level=2)
                add_rich_text(p, text, font_cn="黑体", size=12)
            else:
                p = doc.add_heading("", level=3)
                add_rich_text(p, text, font_cn="黑体", size=12)
            i += 1
            continue

        # table
        if stripped.startswith("|"):
            rows, i = parse_table(lines, i)
            add_table(doc, rows)
            continue

        # lists (cover block = first list right after H1)
        m_ul = re.match(r"^[-*]\s+(.*)", stripped)
        m_ol = re.match(r"^(\d+)[.、]\s+(.*)", stripped)
        if m_ul or m_ol:
            style_name = "List Bullet" if m_ul else "List Number"
            try:
                p = doc.add_paragraph(style=style_name)
            except KeyError:
                p = doc.add_paragraph()
            text = (m_ul or m_ol).group(2) if m_ol else m_ul.group(1)
            if m_ol:
                text = f"{m_ol.group(1)}. {m_ol.group(2)}"
            if in_cover and not cover_done:
                # cover info line: centered key-value
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                add_rich_text(p, text, size=12)
            else:
                add_rich_text(p, text)
            i += 1
            continue

        # normal paragraph
        p = doc.add_paragraph()
        p.paragraph_format.first_line_indent = Pt(24)
        p.paragraph_format.line_spacing = 1.5
        add_rich_text(p, stripped)
        i += 1

    doc.save(docx_path)
    print(f"OK: saved {docx_path}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)
    build(sys.argv[1], sys.argv[2])
