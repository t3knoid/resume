"""Convert the ATS resume HTML (resume_ats.html) into an ATS-friendly Word document.

The DOCX follows the conventions applicant tracking systems such as SmartRecruiters
parse most reliably:

- One column of plain paragraphs: no tables, text boxes, columns, images or shapes.
- Contact details in the document body, not in Word headers/footers (many parsers skip those).
- Word's built-in Heading 1 / Heading 2 styles, so sections and job titles are real structure.
- Bullets typed as "• ", not Word list bullets, which importers turn into a tab plus spaces.
- A hanging indent of about one character on body text. SmartRecruiters re-wraps the text,
  joins the wrapped lines with nothing between them, and turns a line's indent into spaces:
  no indent merges the words at each wrap ("innetwork"), a wide one leaves gaps
  ("in   network"), and about one character gives a single space.
- Standard section names (Professional Summary, Work Experience, Core Skills, Education).
- A common font (Calibri), black text, US Letter page, no decorative characters.
- Profile URLs written out in full and linked, and document title/author metadata set.
"""
import argparse
import re

from bs4 import BeautifulSoup, NavigableString, Tag
from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_BREAK
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

DEFAULT_INPUT = "resume_ats.html"
DEFAULT_OUTPUT = "resume_ats.docx"

FONT = "Calibri"
# About one character at 10.5pt (see module docstring); same as the PDF (html_to_ats_resume.py)
HANGING_INDENT = Pt(6.5)
BLACK = RGBColor(0, 0, 0)
BULLET = "\u2022 "


def clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def set_font(style, size_pt: float, bold: bool = False) -> None:
    font = style.font
    font.name = FONT
    font.size = Pt(size_pt)
    font.bold = bold
    font.italic = False
    font.color.rgb = BLACK
    # East Asian/complex-script font slots too, so Word never substitutes a theme font
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set(qn(attr), FONT)
    for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        rfonts.attrib.pop(qn(attr), None)


def set_spacing(style, before: float, after: float) -> None:
    pf = style.paragraph_format
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.line_spacing = 1.0


def add_bottom_border(style) -> None:
    """Thin rule under section headings: a paragraph border, not a drawn shape."""
    ppr = style.element.get_or_add_pPr()
    pbdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), "000000")
    pbdr.append(bottom)
    ppr.append(pbdr)


def setup_document() -> Document:
    doc = Document()

    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = section.bottom_margin = Inches(0.6)
    section.left_margin = section.right_margin = Inches(0.7)

    styles = doc.styles
    normal = styles["Normal"]
    set_font(normal, 10.5)
    set_spacing(normal, 0, 2)
    normal.paragraph_format.left_indent = HANGING_INDENT
    normal.paragraph_format.first_line_indent = -HANGING_INDENT
    # Mark the text as US English so spelling/parsing tools treat it consistently
    lang = OxmlElement("w:lang")
    lang.set(qn("w:val"), "en-US")
    normal.element.get_or_add_rPr().append(lang)

    name_style = styles.add_style("Resume Name", WD_STYLE_TYPE.PARAGRAPH)
    name_style.base_style = normal
    name_style.paragraph_format.left_indent = Inches(0)
    name_style.paragraph_format.first_line_indent = Inches(0)
    set_font(name_style, 18, bold=True)
    set_spacing(name_style, 0, 2)

    h1 = styles["Heading 1"]
    set_font(h1, 12, bold=True)
    set_spacing(h1, 12, 4)
    h1.paragraph_format.keep_with_next = True
    add_bottom_border(h1)

    h2 = styles["Heading 2"]
    set_font(h2, 11, bold=True)
    set_spacing(h2, 8, 0)
    h2.paragraph_format.keep_with_next = True

    # Not Word's List Bullet: its numbering adds a tab and a wide hanging indent (see module docstring)
    bullet = styles.add_style("Resume Bullet", WD_STYLE_TYPE.PARAGRAPH)
    bullet.base_style = normal
    set_font(bullet, 10.5)
    set_spacing(bullet, 0, 2)
    bullet.paragraph_format.left_indent = HANGING_INDENT
    bullet.paragraph_format.first_line_indent = -HANGING_INDENT

    return doc


def add_hyperlink(paragraph, url: str, text: str) -> None:
    """Add a real (clickable) hyperlink whose visible text is the full URL."""
    r_id = paragraph.part.relate_to(url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), r_id)
    run = OxmlElement("w:r")
    run_text = OxmlElement("w:t")
    run_text.text = text
    run_text.set(qn("xml:space"), "preserve")
    run.append(run_text)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)


def add_inline(paragraph, node) -> None:
    """Append a node's text to paragraph, keeping links and line breaks."""
    for child in node.children:
        if isinstance(child, NavigableString):
            text = re.sub(r"\s+", " ", str(child))
            if text.strip() or (text and paragraph.text):
                paragraph.add_run(text)
        elif isinstance(child, Tag):
            if child.name == "br":
                paragraph.add_run().add_break(WD_BREAK.LINE)
            elif child.name == "a" and child.get("href"):
                add_hyperlink(paragraph, child["href"], clean_text(child.get_text()))
            else:
                add_inline(paragraph, child)


def add_block(doc, el) -> None:
    if el.name == "h1":
        doc.add_paragraph(clean_text(el.get_text()), style="Resume Name")
    elif el.name == "h2":
        doc.add_paragraph(clean_text(el.get_text()), style="Heading 1")
    elif el.name == "h3":
        doc.add_paragraph(clean_text(el.get_text()), style="Heading 2")
    elif el.name == "p":
        # One paragraph per <br>-separated line: contact fields (role, email, phone,
        # links) parse more reliably as separate paragraphs than as soft line breaks
        line = BeautifulSoup("<p></p>", "html.parser").p
        for child in list(el.children):
            if isinstance(child, Tag) and child.name == "br":
                if clean_text(line.get_text()):
                    add_inline(doc.add_paragraph(), line)
                line = BeautifulSoup("<p></p>", "html.parser").p
            else:
                line.append(child)
        if clean_text(line.get_text()):
            add_inline(doc.add_paragraph(), line)
    elif el.name == "ul":
        for li in el.find_all("li", recursive=False):
            paragraph = doc.add_paragraph(style="Resume Bullet")
            paragraph.add_run(BULLET)
            add_inline(paragraph, li)
    else:
        # header/section wrappers: walk their children in order
        for child in el.children:
            if isinstance(child, Tag):
                add_block(doc, child)


def build_docx(html: str, output: str) -> None:
    soup = BeautifulSoup(html, "html.parser")
    doc = setup_document()

    for child in soup.body.children:
        if isinstance(child, Tag):
            add_block(doc, child)

    props = doc.core_properties
    title = soup.title.get_text() if soup.title else ""
    author = soup.find("meta", attrs={"name": "author"})
    props.title = clean_text(title)
    props.author = author["content"] if author else ""
    props.last_modified_by = props.author
    props.subject = "Resume"
    props.comments = ""

    doc.save(output)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Generate an ATS-friendly DOCX resume from the ATS resume HTML.")
    parser.add_argument("-i", "--input", default=DEFAULT_INPUT, help=f"Input HTML file (default: {DEFAULT_INPUT})")
    parser.add_argument("-o", "--output", default=DEFAULT_OUTPUT, help=f"Output DOCX file (default: {DEFAULT_OUTPUT})")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    with open(args.input, "r", encoding="utf-8") as f:
        build_docx(f.read(), args.output)
    print(f"ATS-friendly DOCX resume generated: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
